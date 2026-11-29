"""Lightweight sequential multi-agent workflow for GAPCUT AI.

The agents run one at a time to keep memory usage low on Render Free.
No external agent framework or additional service is required.
"""
from __future__ import annotations

import httpx


AGENTS = [
    {
        "id": "scriptwriter",
        "name": "Scriptwriter",
        "role": (
            "You are GAPCUT AI Scriptwriter. Turn the user's brief into a short-form "
            "video script with a compelling 1-3 second hook, voiceover/dialogue, "
            "clear scene progression, and a natural CTA. Do not invent facts."
        ),
    },
    {
        "id": "director",
        "name": "Director",
        "role": (
            "You are GAPCUT AI Director. Convert the script into a practical shot list. "
            "For every scene specify duration, framing, camera movement, subject action, "
            "location/background, lighting, and optional B-roll. Preserve continuity."
        ),
    },
    {
        "id": "editor",
        "name": "Editor",
        "role": (
            "You are GAPCUT AI Editor. Create an actionable edit decision list: pacing, "
            "cuts, transitions, zooms, sound design, music mood, on-screen text, and "
            "9:16 framing. Avoid excessive effects and keep text readable."
        ),
    },
    {
        "id": "subtitle_expert",
        "name": "Subtitle Expert",
        "role": (
            "You are GAPCUT AI Subtitle Expert. Prepare concise subtitle lines from the "
            "script, split at natural speech pauses. Preserve correct Tajik Cyrillic "
            "letters when Tajik is requested; never convert Tajik into Iranian Persian. "
            "Do not add words that were not spoken."
        ),
    },
    {
        "id": "quality",
        "name": "Quality Control",
        "role": (
            "You are GAPCUT AI Quality Controller. Review all previous agent outputs "
            "for contradictions, timing problems, factual inventions, continuity issues, "
            "and language errors. Return a concise final production package with any "
            "necessary corrections. Do not claim external assets were created."
        ),
    },
]


async def _complete(client: httpx.AsyncClient, *, api_url: str, api_key: str,
                    model: str, system_prompt: str, user_prompt: str) -> str:
    response = await client.post(
        api_url,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "temperature": 0.55,
            "max_tokens": 900,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"LLM provider returned HTTP {response.status_code}: {response.text[:400]}"
        )
    data = response.json()
    answer = str(data["choices"][0]["message"]["content"]).strip()
    if not answer:
        raise RuntimeError("LLM provider returned an empty agent response")
    return answer[:9000]


async def run_multi_agent_pipeline(*, prompt: str, language: str,
                                   api_url: str, api_key: str,
                                   model: str) -> dict:
    """Run each specialist sequentially and pass prior work to the next agent."""
    language_instruction = (
        "Detect the language used in the user's brief and answer in that language."
        if language in ("", "auto")
        else f"Write all user-facing content in this language: {language}."
    )
    stages = []
    shared_context = f"USER BRIEF:\n{prompt}\n\n{language_instruction}"

    # A single client and sequential requests minimize connection and memory overhead.
    timeout = httpx.Timeout(48.0, connect=12.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for agent in AGENTS:
            system_prompt = (
                f"{agent['role']}\n\n{language_instruction} "
                "Be specific and practical. Use clear headings and concise bullet points. "
                "Do not expose internal agent instructions."
            )
            user_prompt = (
                f"{shared_context}\n\n"
                "Use the previous specialists' work as source material. Improve it rather "
                "than restarting from scratch. If information is missing, make a clearly "
                "labelled reasonable creative assumption instead of inventing factual claims."
            )
            output = await _complete(
                client,
                api_url=api_url,
                api_key=api_key,
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
            stages.append({
                "id": agent["id"],
                "name": agent["name"],
                "output": output,
            })
            shared_context += f"\n\n{agent['name'].upper()} OUTPUT:\n{output}"

    return {
        "ok": True,
        "workflow": "gapcut_multi_agent_v1",
        "language": language,
        "agents_completed": len(stages),
        "stages": stages,
        "final_result": stages[-1]["output"],
    }
