import json
import re
from html.parser import HTMLParser
from typing import Any

_JSON_LD_TYPE = "application/ld+json"
_RECIPE_TYPE = re.compile(r'"@type"\s*:\s*(?:\[[^\]]{0,200})?"(?:[^"]{0,100}[/:#])?Recipe"')


class JsonLdError(Exception):
    """레시피 구조 정보를 찾지 못했는데 읽지 못한 JSON-LD 블록이 있다. "구조 정보가 없다"고 단정할 수 없다."""


class _JsonLdBlocks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[str] = []
        self._current: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and any(
            # "application/ld+json; charset=utf-8"처럼 매개변수가 붙어도 앞부분만 본다
            name == "type" and (value or "").split(";")[0].strip().lower() == _JSON_LD_TYPE
            for name, value in attrs
        ):
            self._current = []

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag == "script":
            self.set_cdata_mode(tag)  # 브라우저처럼 <script/>를 닫힌 것으로 보지 않는다
        else:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            self._current.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._current is not None:
            self.blocks.append("".join(self._current))
            self._current = None

    def close(self) -> None:
        super().close()
        # </script> 없이 페이지가 끝나도 그때까지 받은 내용을 블록으로 본다
        if self._current is not None:
            self.blocks.append("".join(self._current))
            self._current = None


def find_recipe(html: str) -> dict[str, Any] | None:
    """페이지의 JSON-LD 블록에서 @type이 Recipe인 첫 객체를 고치지 않고 돌려준다. 없으면 None."""
    parser = _JsonLdBlocks()
    parser.feed(html)
    parser.close()
    found: dict[str, Any] | None = None
    broken = 0
    for block in (text.strip().removeprefix("\ufeff").strip() for text in parser.blocks):
        if not block:
            continue
        try:
            # 문자열 안에 줄바꿈을 그대로 넣는 사이트가 있어 strict=False로 읽는다
            data = json.loads(block, strict=False)
            recipe = _find_in(data)
        except (ValueError, RecursionError):
            # 문법 오류(JSONDecodeError)와 아주 긴 정수(ValueError), 아주 깊은 중첩(RecursionError)
            # 깨진 것이 이 페이지의 레시피일 수 있으니, 다른 블록의 (관련) 레시피로 대신하지 않는다
            if _RECIPE_TYPE.search(block):
                raise JsonLdError("레시피가 든 JSON-LD 블록을 JSON으로 읽지 못했다") from None
            broken += 1
            continue
        if recipe is not None and found is None:
            found = recipe
    if found is not None:
        return found
    if broken:
        raise JsonLdError(f"JSON으로 읽지 못한 JSON-LD 블록 {broken}개")
    return None


def _find_in(data: Any) -> dict[str, Any] | None:
    if isinstance(data, list):
        for item in data:
            found = _find_in(item)
            if found is not None:
                return found
        return None
    if not isinstance(data, dict):
        return None
    kind = data.get("@type")
    if any(_is_recipe_type(each) for each in (kind if isinstance(kind, list) else [kind])):
        return data
    # 다른 자리(mainEntity·hasPart 등)는 관련 레시피를 잡을 수 있어 보지 않는다
    return _find_in(data.get("@graph"))


def _is_recipe_type(kind: Any) -> bool:
    # "Recipe" 말고 "schema:Recipe"·"https://schema.org/Recipe"처럼 접두어나 주소를 붙여 쓰기도 한다
    return isinstance(kind, str) and re.split(r"[/:#]", kind)[-1] == "Recipe"
