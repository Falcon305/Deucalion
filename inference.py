"""Route typed model calls and account for usage within one investigation."""

import json
import os
import time

import httpx
from openai import OpenAI


class Inference:
    def __init__(self, timeout=100):
        self.provider = os.getenv("DEUCALION_PROVIDER", "openai")
        self.model = os.environ["DEUCALION_MODEL"]
        self.deadline = time.monotonic() + timeout
        self.calls = []

    def ask(self, phase, instructions, data, schema):
        model = self.model
        if phase == "triage":
            model = os.getenv("DEUCALION_TRIAGE_MODEL") or self.model
        start = time.monotonic()
        timeout = self.deadline - start
        if timeout <= 0:
            raise TimeoutError("Investigation budget exhausted")
        content = json.dumps(data)
        if self.provider == "ollama":
            response = httpx.post(
                "http://127.0.0.1:11434/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": schema.model_json_schema(),
                    "messages": [
                        {"role": "system", "content": instructions},
                        {"role": "user", "content": content},
                    ],
                    "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 256},
                },
                timeout=timeout,
            )
            response.raise_for_status()
            payload = response.json()
            incoming = payload.get("prompt_eval_count", 0)
            outgoing = payload.get("eval_count", 0)
            cost = 0
            result = schema.model_validate_json(payload["message"]["content"])
        elif self.provider == "openai":
            response = OpenAI(timeout=timeout, max_retries=0).responses.parse(
                model=model,
                store=False,
                instructions=instructions,
                input=content,
                text_format=schema,
            )
            result = response.output_parsed
            incoming = response.usage.input_tokens if response.usage else None
            outgoing = response.usage.output_tokens if response.usage else None
            prefix = "TRIAGE_" if model != self.model else ""
            rates = [
                os.getenv(prefix + name + "_PER_MILLION")
                for name in ("INPUT", "OUTPUT")
            ]
            cost = None
            if response.usage and all(rates):
                cost = (incoming * float(rates[0]) + outgoing * float(rates[1])) / 1e6
        else:
            raise ValueError("Unknown DEUCALION_PROVIDER")
        self.calls.append(
            dict(
                phase=phase,
                model=model,
                input_tokens=incoming,
                output_tokens=outgoing,
                cost=cost,
                latency_ms=round(1000 * (time.monotonic() - start), 1),
            )
        )
        if time.monotonic() > self.deadline:
            raise TimeoutError("Investigation budget exhausted")
        return result

    def usage(self):
        totals = {}
        for key in ("input_tokens", "output_tokens", "cost"):
            values = [call[key] for call in self.calls]
            totals[key] = None if None in values else sum(values)
        return dict(provider=self.provider, calls=self.calls, **totals)
