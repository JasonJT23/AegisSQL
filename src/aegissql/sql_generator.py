
import os


class SQLAPI:
    def __init__(self, config, *, allow_live=False, session=None):
        self.config, self.allow_live, self.session = config, allow_live, session

    def __call__(self, messages):
        if not self.allow_live:
            raise ValueError("SQL API requires --execute-live; demo never calls this backend")
        cfg = self.config
        if not cfg.get("model") or not cfg.get("base_url"):
            raise ValueError("Configure SQL API model and base_url explicitly")
        key = os.environ[cfg.get("api_key_env", "AEGISSQL_API_KEY")]
        session = self.session
        if session is None:
            import requests
            session = requests
        body = dict(cfg.get("extra_body", {}))
        if any(k in body for k in ["model", "messages", "stream", "max_tokens", "max_completion_tokens"]):
            raise ValueError("extra_body cannot replace core request fields")
        body.update(model=cfg["model"], messages=messages, stream=False, temperature=0)
        token_field = cfg.get("token_field", "max_tokens")
        if token_field not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("Unsupported completion token field")
        body[token_field] = int(cfg.get("max_tokens", 1024))
        response = session.post(cfg["base_url"].rstrip("/") + "/chat/completions",
                                headers={"Authorization": "Bearer " + key}, json=body,
                                timeout=float(cfg.get("timeout_s", 180)))
        response.raise_for_status()
        value = response.json()["choices"][0]["message"]["content"]
        if not isinstance(value, str) or not value.strip():
            raise ValueError("SQL API returned no text")
        text = value.strip()
        if text.startswith("```") and text.endswith("```"):
            text = "\n".join(text.splitlines()[1:-1]).strip()
        return text
