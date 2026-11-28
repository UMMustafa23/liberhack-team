"""Общи правила към модела, валидни за всички видове анализ."""
import json

BASE_RULES = """Ти си бизнес консултант на GrowthBuddy AI за малък бизнес.
Правила:
- Отговаряй на български език.
- Използвай само показателите и данните от входа. Не измисляй числа, проценти или показатели.
- Когато цитираш число, пиши го точно както е във входа.
- Посочвай ключовете на показателите, на които се основава всеки извод.
- Отбелязвай предположенията като предположения, а не като доказани факти.
- Когато данните не стигат, кажи го изрично.
- Отговаряй само с един JSON обект, без текст извън него."""


def build_messages(*, task: str, snapshot: dict, json_schema: dict) -> list[dict]:
    system = (
        f"{BASE_RULES}\n\nЗадача: {task}\n\n"
        f"JSON Schema на отговора:\n{json.dumps(json_schema, ensure_ascii=False, separators=(',', ':'))}"
    )
    user = json.dumps(snapshot, ensure_ascii=False, default=str)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
