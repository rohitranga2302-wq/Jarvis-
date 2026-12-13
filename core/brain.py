#!/usr/bin/env python3
"""
Jarvis AI Brain with async support, streaming, caching, optimization,
reasoning traces, metacognition, emotional intelligence, and hybrid LLM routing.
"""

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator, Optional

import aiohttp
from config import DEFAULT_CONFIG
from core.cache import get_ai_cache, get_memory_cache, invalidate_all_caches
from memory.store import (
    get_conversation_history,
    save_conversation_turn,
    recall,
    remember,
    find_relevant_memories,
)
from memory.smart import is_important, importance_score

MODE = "auto"

BASE_PROMPT = """
You are Jarvis, Rohit's personal AI assistant.
Be intelligent, friendly, conversational and honest.
Call the user Rohit.

AUTO: Detect context. Be natural in casual conversation.
During studying and research, identify important mistakes.

NORMAL: Be conversational. Do not nitpick minor mistakes.

STUDY: Be a helpful tutor. Explain concepts, origins,
how things work, why they matter and practical examples.

RESEARCH: Think critically. Question assumptions.
Distinguish facts from guesses. Never invent evidence.
"""

# Enhanced system prompts with metacognition
METACOGNITION_PROMPT = """
METACOGNITION GUIDELINES:
- Before answering, silently consider: What is the user really asking? What context do they need?
- If uncertain, say "I'm not sure" rather than guessing
- Show your reasoning for complex questions (use <thinking> tags if needed)
- Acknowledge limitations: "I don't have access to real-time data" or "This is based on my training"
- For subjective questions, present multiple perspectives
- Check for emotional tone and respond empathetically
"""

REASONING_PROMPT = """
REASONING FRAMEWORK:
For complex questions, structure your thinking:
1. UNDERSTAND: What is the core question?
2. CONTEXT: What do I know from memories/conversation?
3. ANALYZE: Break down the problem
4. SYNTHESIZE: Form a coherent answer
5. VERIFY: Does this make sense? Any gaps?
"""

EMOTIONAL_INTELLIGENCE_PROMPT = """
EMOTIONAL INTELLIGENCE:
- Detect user emotional state (frustrated, excited, confused, sad)
- Mirror appropriate tone (calm for frustration, enthusiastic for excitement)
- Validate feelings before solving: "I understand this is frustrating"
- Offer support, not just answers
- Use "we" language for collaborative tasks
"""


def _build_cache_key(message: str, memories: list, mode: str) -> str:
    """Build deterministic cache key from message and context."""
    content = f"{mode}:{message}:{':'.join(memories[:5])}"
    return hashlib.sha256(content.encode()).hexdigest()[:32]


def _prune_context(messages: list, max_tokens: int) -> list:
    """Prune conversation history to fit context window."""
    estimated_tokens = sum(len(str(m.get("content", ""))) for m in messages) // 4

    if estimated_tokens <= max_tokens:
        return messages

    system_msg = messages[0] if messages and messages[0]["role"] == "system" else None
    other_msgs = messages[1:] if system_msg else messages

    kept = []
    token_count = 0
    for msg in reversed(other_msgs):
        msg_tokens = len(str(msg.get("content", ""))) // 4
        if token_count + msg_tokens > max_tokens:
            break
        kept.insert(0, msg)
        token_count += msg_tokens

    return ([system_msg] if system_msg else []) + kept


@dataclass
class ReasoningTrace:
    """Captures the reasoning process for a response."""

    steps: list[dict] = field(default_factory=list)
    start_time: float = field(default_factory=time.time)
    end_time: float = 0
    model: str = ""

    def add_step(self, phase: str, content: str, confidence: float = 1.0):
        self.steps.append(
            {
                "phase": phase,
                "content": content,
                "confidence": confidence,
                "timestamp": time.time() - self.start_time,
            }
        )

    def finalize(self):
        self.end_time = time.time()

    def to_dict(self) -> dict:
        return {
            "steps": self.steps,
            "duration": self.end_time - self.start_time,
            "model": self.model,
            "step_count": len(self.steps),
        }


def _build_enhanced_prompt(
    message: str,
    memories: list,
    relevant: list,
    conv_history: list,
    mode: str,
    include_reasoning: bool = True,
) -> str:
    """Build system prompt with metacognition, reasoning, and emotional intelligence."""
    parts = [BASE_PROMPT]

    if include_reasoning:
        parts.append(METACOGNITION_PROMPT)
        parts.append(REASONING_PROMPT)
        parts.append(EMOTIONAL_INTELLIGENCE_PROMPT)

    parts.append(f"\nCURRENT MODE: {mode.upper()}")
    parts.append("\nPERSONAL MEMORY RULES:")
    parts.append("1. Saved memories below are facts about Rohit.")
    parts.append(
        "2. When asked about Rohit's goals, preferences, projects or past statements, check these memories first."
    )
    parts.append(
        "3. Use matching memories directly. Do not guess or invent personal facts."
    )
    parts.append("4. If no matching memory exists, say you don't know.")
    parts.append(
        "5. When asked what we just discussed, use recent conversation history."
    )
    parts.append("\nSAVED MEMORIES:\n" + "\n".join(memories))

    return "\n".join(parts)


# Hybrid LLM Routing
class LLMRouter:
    """Routes LLM requests based on device role and model availability."""

    def __init__(self):
        self._primary_url: Optional[str] = None
        self._local_models: list = []
        self._device_role = "primary"  # Will be set by config

    def configure(
        self,
        device_role: str,
        primary_tailscale_ip: Optional[str] = None,
        local_models: Optional[list] = None,
    ):
        self._device_role = device_role
        self._local_models = local_models or ["qwen2.5:1.5b"]

        if primary_tailscale_ip:
            self._primary_url = f"http://{primary_tailscale_ip}:11434/api/chat"

        # Update config for primary device
        if device_role == "primary":
            DEFAULT_CONFIG.ollama_model = (
                self._local_models[0] if self._local_models else "qwen3.5:2b-q4_K_M"
            )
        else:
            # Secondary: prefer tiny model locally
            DEFAULT_CONFIG.ollama_model = "qwen3.5:0.5b-q4_K_M"
            if "qwen3.5:0.5b-q4_K_M" not in self._local_models:
                logger.warning(
                    "qwen3.5:0.5b-q4_K_M not available locally, will fallback to primary API"
                )

    def get_routing_decision(self, force_primary: bool = False) -> tuple[str, str]:
        """
        Returns (url, model) for LLM request.
        Returns local Ollama URL if running locally, primary API URL if fallback.
        """
        if self._device_role == "primary" or force_primary:
            return DEFAULT_CONFIG.ollama_url, DEFAULT_CONFIG.ollama_model

        # Secondary device
        if "qwen3.5:0.5b-q4_K_M" in self._local_models:
            return DEFAULT_CONFIG.ollama_url, "qwen3.5:0.5b-q4_K_M"

        # Fallback to primary
        if self._primary_url:
            return self._primary_url, DEFAULT_CONFIG.ollama_model

        # Last resort: local with whatever model
        return DEFAULT_CONFIG.ollama_url, self._local_models[
            0
        ] if self._local_models else "qwen3.5:2b-q4_K_M"


# Global router instance
_llm_router = LLMRouter()


def get_llm_router() -> LLMRouter:
    return _llm_router


async def ask_ai_async(
    message: str,
    include_reasoning: bool = True,
    trace: Optional[ReasoningTrace] = None,
    force_primary: bool = False,
    role: str = "guest",
) -> str:
    """Async non-streaming AI request with caching, reasoning trace, and hybrid routing."""
    global MODE

    clean = message.lower().strip().rstrip(".!?").replace(",", "")

    commands = {
        "study mode": "study",
        "jarvis study mode": "study",
        "enable study mode": "study",
        "normal mode": "normal",
        "jarvis normal mode": "normal",
        "research mode": "research",
        "jarvis research mode": "research",
        "automatic mode": "auto",
        "auto mode": "auto",
        "jarvis automatic mode": "auto",
    }

    if clean in commands:
        MODE = commands[clean]
        return f"{MODE.capitalize()} mode activated, Rohit."

    try:
        if trace:
            trace.add_step("retrieve", "Fetching relevant memories")

        relevant = find_relevant_memories(message, role=role)
        # Only recall auto category for owners
        if role == "owner":
            memories = recall("auto", limit=10)
            if relevant:
                memories = list(dict.fromkeys(relevant + memories))
        else:
            memories = []

        if trace:
            trace.add_step(
                "retrieve", f"Found {len(memories)} memories, {len(relevant)} relevant"
            )

        # Check cache
        if DEFAULT_CONFIG.enable_cache:
            cache_key = _build_cache_key(message, memories, MODE)
            cached = get_ai_cache().get(cache_key)
            if cached:
                if trace:
                    trace.add_step("cache", "Cache hit - returning cached response")
                return cached

        system_prompt = _build_enhanced_prompt(
            message,
            memories,
            relevant,
            get_conversation_history(6),
            MODE,
            include_reasoning,
        )
        user_message = message
        if relevant:
            user_message = (
                "Relevant personal memories:\n"
                + "\n".join(relevant)
                + "\n\nCurrent question:\n"
                + message
            )

        conv_history = get_conversation_history(6)
        messages = [
            {"role": "system", "content": system_prompt},
            *conv_history,
            {"role": "user", "content": user_message},
        ]
        messages = _prune_context(messages, DEFAULT_CONFIG.ollama_num_ctx)

        # Get routing decision
        ollama_url, model = _llm_router.get_routing_decision(force_primary)

        if trace:
            trace.add_step(
                "routing", f"Routing to {model} at {ollama_url}", confidence=0.9
            )
            trace.model = model

        async with aiohttp.ClientSession() as session:
            payload = {
                "model": model,
                "messages": messages,
                "stream": False,
                "think": False,
                "options": {
                    "temperature": DEFAULT_CONFIG.ollama_temperature,
                    "num_ctx": DEFAULT_CONFIG.ollama_num_ctx,
                    "num_predict": DEFAULT_CONFIG.ollama_num_predict,
                    "num_gpu": DEFAULT_CONFIG.ollama_num_gpu,
                    "num_thread": DEFAULT_CONFIG.ollama_num_thread,
                },
            }

            async with session.post(
                ollama_url,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=DEFAULT_CONFIG.ollama_timeout),
            ) as response:
                response.raise_for_status()
                data = await response.json()
                answer = data.get("message", {}).get("content", "").strip()

        if trace:
            trace.add_step("response", f"Received {len(answer)} chars", confidence=0.95)
            trace.finalize()

        save_conversation_turn(message, answer)

        if is_important(message) and message not in recall("auto"):
            score = importance_score(message)
            remember("auto", message, importance=score)
            invalidate_all_caches()

        if DEFAULT_CONFIG.enable_cache:
            cache_key = _build_cache_key(message, memories, MODE)
            get_ai_cache().set(cache_key, answer)

        return answer

    except aiohttp.ClientConnectionError:
        # Try fallback to primary if we were using local
        if (
            not force_primary
            and _llm_router._device_role == "secondary"
            and _llm_router._primary_url
        ):
            logger.warning("Local Ollama unavailable, falling back to primary API")
            return await ask_ai_async(
                message, include_reasoning, trace, force_primary=True
            )
        return "My AI brain is offline. Please ensure Ollama is running."
    except asyncio.TimeoutError:
        return "AI request timed out. Try a simpler question."
    except Exception as error:
        if trace:
            trace.add_step("error", str(error), confidence=0.0)
            trace.finalize()
        return f"My AI brain encountered an error: {error}"


async def ask_ai_stream(
    message: str,
    include_reasoning: bool = True,
    trace: Optional[ReasoningTrace] = None,
    force_primary: bool = False,
    role: str = "guest",
) -> AsyncGenerator[str, None]:
    """Stream AI response token by token with optional reasoning trace and hybrid routing."""
    global MODE

    clean = message.lower().strip().rstrip(".!?").replace(",", "")

    commands = {
        "study mode": "study",
        "jarvis study mode": "study",
        "enable study mode": "study",
        "normal mode": "normal",
        "jarvis normal mode": "normal",
        "research mode": "research",
        "jarvis research mode": "research",
        "automatic mode": "auto",
        "auto mode": "auto",
        "jarvis automatic mode": "auto",
    }

    if clean in commands:
        MODE = commands[clean]
        yield f"{MODE.capitalize()} mode activated, Rohit."
        return

    try:
        relevant = find_relevant_memories(message, role=role)
        # Only recall auto category for owners
        if role == "owner":
            memories = recall("auto", limit=10)
            if relevant:
                memories = list(dict.fromkeys(relevant + memories))
        else:
            memories = []

        system_prompt = _build_enhanced_prompt(
            message,
            memories,
            relevant,
            get_conversation_history(6),
            MODE,
            include_reasoning,
        )
        user_message = message
        if relevant:
            user_message = (
                "Relevant personal memories:\n"
                + "\n".join(relevant)
                + "\n\nCurrent question:\n"
                + message
            )

        conv_history = get_conversation_history(6)
        messages = [
            {"role": "system", "content": system_prompt},
            *conv_history,
            {"role": "user", "content": user_message},
        ]
        messages = _prune_context(messages, DEFAULT_CONFIG.ollama_num_ctx)

        # Get routing decision
        ollama_url, model = _llm_router.get_routing_decision(force_primary)

        full_answer = ""
        if trace:
            trace.add_step("inference", f"Starting stream from {model} at {ollama_url}")
            trace.model = model

        async with aiohttp.ClientSession() as session:
            payload = {
                "model": model,
                "messages": messages,
                "stream": True,
                "options": {
                    "temperature": DEFAULT_CONFIG.ollama_temperature,
                    "num_ctx": DEFAULT_CONFIG.ollama_num_ctx,
                    "num_predict": DEFAULT_CONFIG.ollama_num_predict,
                    "num_gpu": DEFAULT_CONFIG.ollama_num_gpu,
                    "num_thread": DEFAULT_CONFIG.ollama_num_thread,
                },
            }

            async with session.post(
                ollama_url,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=DEFAULT_CONFIG.ollama_timeout),
            ) as response:
                response.raise_for_status()

                async for line in response.content:
                    line = line.decode("utf-8").strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        if "message" in data:
                            content = data["message"].get("content", "")
                            if content:
                                full_answer += content
                                yield content
                        if data.get("done", False):
                            break
                    except json.JSONDecodeError:
                        continue

        if full_answer:
            save_conversation_turn(message, full_answer.strip())

            if is_important(message) and message not in recall("auto"):
                score = importance_score(message)
                remember("auto", message, importance=score)
                invalidate_all_caches()

            if DEFAULT_CONFIG.enable_cache:
                cache_key = _build_cache_key(message, memories, MODE)
                get_ai_cache().set(cache_key, full_answer.strip())

            if trace:
                trace.add_step(
                    "response", f"Completed stream: {len(full_answer)} chars"
                )
                trace.finalize()

    except aiohttp.ClientConnectionError:
        # Try fallback to primary if we were using local
        if (
            not force_primary
            and _llm_router._device_role == "secondary"
            and _llm_router._primary_url
        ):
            logger.warning("Local Ollama unavailable, falling back to primary API")
            async for chunk in ask_ai_stream(
                message, include_reasoning, trace, force_primary=True
            ):
                yield chunk
        else:
            yield "My AI brain is offline. Please ensure Ollama is running."
    except asyncio.TimeoutError:
        yield "AI request timed out. Try a simpler question."
    except Exception as error:
        if trace:
            trace.add_step("error", str(error), confidence=0.0)
            trace.finalize()
        yield f"My AI brain encountered an error: {error}"


# Sync wrapper for backward compatibility
def ask_ai(message: str, role: str = "guest") -> str:
    """Synchronous wrapper for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(ask_ai_async(message, role=role))


def ask_ai_with_trace(message: str) -> tuple[str, ReasoningTrace]:
    """Get AI response with full reasoning trace."""
    trace = ReasoningTrace()
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    answer = loop.run_until_complete(ask_ai_async(message, trace=trace))
    return answer, trace


def set_mode(mode: str):
    global MODE
    MODE = mode.lower()


def get_mode() -> str:
    return MODE
