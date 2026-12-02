import json
import re
from html.parser import HTMLParser
from typing import Any

_JSON_LD_TYPE = "application/ld+json"
# JSON을 HTML 주석이나 CDATA로 감싼 블록. 감싸는 표시 앞뒤에 // 나 /* */ 를 붙이기도 한다
_WRAPPED = re.compile(
    r"(?://|/\*)?\s*(?:<!--|<!\[CDATA\[)\s*(?:\*/)?(.*?)(?://|/\*)?\s*(?:-->|\]\]>)\s*(?:\*/)?", re.DOTALL
)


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
    broken = 0
    for block in map(_unwrap, parser.blocks):
        if not block:
            continue
        try:
            # 문자열 안에 줄바꿈을 그대로 넣는 사이트가 있어 strict=False로 읽는다
            data = json.loads(block, strict=False)
            recipe = _find_in(data)
        except (ValueError, RecursionError):
            # 문법 오류(JSONDecodeError)와 아주 긴 정수(ValueError), 아주 깊은 중첩(RecursionError)
            broken += 1
            continue
        if recipe is not None:
            return recipe
    if broken:
        raise JsonLdError(f"JSON으로 읽지 못한 JSON-LD 블록 {broken}개")
    return None


def _unwrap(block: str) -> str:
    text = block.strip().removeprefix("\ufeff").strip()
    wrapped = _WRAPPED.fullmatch(text)
    return wrapped.group(1).strip() if wrapped else text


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
    # 페이지(WebPage)가 주된 내용을 mainEntity나 hasPart에 담기도 한다. 관련 레시피를 잡지 않게 다른 자리는 보지 않는다
    return _find_in(data.get("@graph")) or _find_in(data.get("mainEntity")) or _find_in(data.get("hasPart"))


def _is_recipe_type(kind: Any) -> bool:
    # "Recipe" 말고 "schema:Recipe"·"https://schema.org/Recipe"처럼 접두어나 주소를 붙여 쓰기도 한다
    return isinstance(kind, str) and re.split(r"[/:#]", kind)[-1] == "Recipe"
