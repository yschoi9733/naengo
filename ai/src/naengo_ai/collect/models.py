import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

# Claude에게 받는 모양이면서 DB(jsonb)에 담는 모양이다. 클래스 docstring은 Claude에 보내는 스키마에 설명으로 실리므로,
# 여기서는 주석으로 적는다


def _without_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Postgres가 받지 않는 NUL 문자가 있다")
    return value


# 유니코드에서는 글자인데 화면에 보이지 않는 것: 결합용 빈 글자, 한글 채움 문자, 점자 빈칸, 변형 선택자
_INVISIBLE = re.compile("[\u034f\u115f\u1160\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")


def is_visible(c: str) -> bool:
    return c.isprintable() and not c.isspace() and not _INVISIBLE.match(c)


def _visible(value: str) -> str:
    if not any(map(is_visible, value)):
        raise ValueError("보이는 글자가 없다")
    return _without_nul(value)


Text = Annotated[str, AfterValidator(_without_nul)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_visible)]
# 재료 표준 사전에 올릴 수 있는 이름. Spring이 50자까지 받는다(Ingredient.MAX_NAME_LENGTH)
IngredientName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50), AfterValidator(_visible)
]
PositiveInt = Annotated[int, Field(ge=1)]


class DraftIngredient(BaseModel):
    display_name: Name  # 화면에 보일 이름("다진 마늘")
    match_name: IngredientName  # 재료 표준 사전에서 찾을 이름("마늘")
    amount: Text | None  # 원문에 적힌 양 그대로
    source_line: int | None  # 원본 재료 줄 번호. 조리 단계에만 나온 재료는 None이다


class ExcludedLine(BaseModel):
    source_line: int
    reason: Name


class RecipeDraft(BaseModel):
    title: Name
    servings: PositiveInt | None
    cook_minutes: PositiveInt | None
    ingredients: list[DraftIngredient]
    excluded_lines: list[ExcludedLine]  # 원본 재료 줄 가운데 재료가 아니라서 뺀 줄
    steps: list[Name]


class AliasSuggestion(BaseModel):  # 사전에 이미 있는 재료의 다른 이름이다
    kind: Literal["alias"]
    ingredient_id: int
    ingredient_name: Name  # 그 재료의 표준 이름. id와 맞는지 확인하고, 사전을 새로 만들어 id가 바뀌어도 알 수 있게 둔다


class NewIngredientSuggestion(BaseModel):  # 사전에 없는 재료다
    kind: Literal["new"]
    standard_name: IngredientName
    allergens: list[str]  # 알레르기 코드


Suggestion = AliasSuggestion | NewIngredientSuggestion
