import json
import time

import pytest
from fake_site import fake_recipe, page_with_json_ld, recipe_page

from naengo_ai.collect.jsonld import JsonLdError, find_recipe


def test_객체_하나로_든_레시피를_고치지_않고_꺼낸다():
    recipe = fake_recipe()

    assert find_recipe(recipe_page(recipe)) == recipe


def test_배열_안의_레시피를_찾는다():
    recipe = fake_recipe()
    block = json.dumps([{"@type": "BreadcrumbList"}, recipe], ensure_ascii=False)

    assert find_recipe(page_with_json_ld(block)) == recipe


def test_graph_안의_레시피를_찾는다():
    recipe = fake_recipe()
    block = json.dumps({"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, recipe]}, ensure_ascii=False)

    assert find_recipe(page_with_json_ld(block)) == recipe


@pytest.mark.parametrize("kind", ["schema:Recipe", "http://schema.org/Recipe", "https://schema.org/Recipe"])
def test_type에_접두어나_주소가_붙어도_찾는다(kind):
    recipe = {**fake_recipe(), "@type": kind}

    assert find_recipe(recipe_page(recipe)) == recipe


def test_type이_Recipe로_끝나지_않으면_레시피가_아니다():
    assert find_recipe(page_with_json_ld(json.dumps({"@type": "https://schema.org/RecipeCollection"}))) is None


def test_type이_배열이어도_찾는다():
    recipe = {**fake_recipe(), "@type": ["Recipe", "NewsArticle"]}

    assert find_recipe(recipe_page(recipe)) == recipe


def test_레시피가_아닌_블록은_건너뛰고_다음_블록에서_찾는다():
    recipe = fake_recipe()
    blocks = [json.dumps({"@type": "Organization", "name": "가짜 회사"}), json.dumps(recipe, ensure_ascii=False)]

    assert find_recipe(page_with_json_ld(*blocks)) == recipe


def test_문자열_안에_줄바꿈이_그대로_있어도_읽는다():
    block = '{"@type": "Recipe", "name": "가짜\n레시피"}'

    assert find_recipe(page_with_json_ld(block)) == {"@type": "Recipe", "name": "가짜\n레시피"}


def test_type_속성의_대소문자와_공백을_가리지_않는다():
    page = '<script type=" Application/LD+JSON ">{"@type": "Recipe", "name": "가짜"}</script>'

    assert find_recipe(page) == {"@type": "Recipe", "name": "가짜"}


def test_구조_정보가_없거나_레시피가_아니면_None이다():
    assert find_recipe("<html><body><script>var a = 1;</script></body></html>") is None
    assert find_recipe(page_with_json_ld(json.dumps({"@type": "WebSite"}))) is None


def test_읽지_못한_블록이_있는데_레시피를_못_찾으면_없다고_단정하지_않는다():
    with pytest.raises(JsonLdError):
        find_recipe(page_with_json_ld('{"@type": "Recipe", "name": '))


def test_읽지_못한_블록이_있어도_다른_블록에_레시피가_있으면_꺼낸다():
    recipe = fake_recipe()

    assert find_recipe(page_with_json_ld("{망가진", json.dumps(recipe, ensure_ascii=False))) == recipe


@pytest.mark.parametrize(
    "block",
    ['{"@type": "Recipe", "yield": ' + "1" * 5000 + "}", "[" * 100_000 + "]" * 100_000],
    ids=["아주 긴 정수", "아주 깊은 중첩"],
)
def test_파이썬이_읽지_못하는_JSON도_읽지_못한_블록으로_센다(block):
    with pytest.raises(JsonLdError):
        find_recipe(page_with_json_ld(block))


def test_script가_닫히지_않고_페이지가_끝나도_읽는다():
    page = '<html><head><script type="application/ld+json">{"@type": "Recipe", "name": "가짜"}'

    assert find_recipe(page) == {"@type": "Recipe", "name": "가짜"}


def test_type에_매개변수가_붙어도_읽는다():
    page = '<script type="application/ld+json; charset=utf-8">{"@type": "Recipe", "name": "가짜"}</script>'

    assert find_recipe(page) == {"@type": "Recipe", "name": "가짜"}


def test_BOM이_붙은_블록도_읽는다():
    recipe = fake_recipe()

    assert find_recipe(page_with_json_ld("\ufeff" + json.dumps(recipe, ensure_ascii=False))) == recipe


@pytest.mark.parametrize("template", ["<!--%s-->", "//<![CDATA[\n%s\n//]]>", "<!--" + " " * 50_000 + "%s"])
def test_주석이나_CDATA로_감싼_블록은_읽지_못한_것으로_센다(template):
    with pytest.raises(JsonLdError):
        find_recipe(page_with_json_ld(template % json.dumps(fake_recipe(), ensure_ascii=False)))


@pytest.mark.parametrize(
    "kind", ['"Recipe"', '"schema:Recipe"', '"https://schema.org/Recipe"', '["NewsArticle", "Recipe"]']
)
def test_레시피가_든_블록이_깨졌으면_다른_블록의_레시피로_대신하지_않는다(kind):
    broken = f'{{"@type": {kind}, "name": "본문",}}'

    related = json.dumps(fake_recipe("관련"), ensure_ascii=False)
    for blocks in [(broken, related), (related, broken)]:
        with pytest.raises(JsonLdError):
            find_recipe(page_with_json_ld(*blocks))


@pytest.mark.parametrize("block", ["", "  \n", "\ufeff"])
def test_빈_블록은_읽지_못한_블록으로_세지_않는다(block):
    assert find_recipe(page_with_json_ld(block)) is None


def test_스스로_닫은_script_태그도_읽는다():
    page = '<script type="application/ld+json"/>{"@type": "Recipe", "name": "가짜 <b>"}</script><p>뒤</p>'

    assert find_recipe(page) == {"@type": "Recipe", "name": "가짜 <b>"}


@pytest.mark.parametrize("place", ["mainEntity", "hasPart", "relatedLink"])
def test_다른_자리에_든_관련_레시피는_그_페이지의_레시피로_보지_않는다(place):
    recipe = fake_recipe("본문")
    related = {"@type": "CollectionPage", place: [fake_recipe("관련")]}
    block = json.dumps({"@graph": [related, recipe]}, ensure_ascii=False)

    assert find_recipe(page_with_json_ld(block)) == recipe
    assert find_recipe(page_with_json_ld(json.dumps(related))) is None


@pytest.mark.parametrize(
    "broken", ['{"@type": "WebSite", "name": "10000Recipe",}', '{"@type": "RecipeCollection",}', '{"name": "Recipe",}']
)
def test_레시피가_아닌_블록이_깨졌으면_다른_블록의_레시피를_꺼낸다(broken):
    recipe = fake_recipe()

    assert find_recipe(page_with_json_ld(broken, json.dumps(recipe, ensure_ascii=False))) == recipe


def test_깨진_블록이_아주_길어도_금방_읽는다():
    block = '{"@type": [' * 20_000

    started = time.perf_counter()
    with pytest.raises(JsonLdError):
        find_recipe(page_with_json_ld(block))
    assert time.perf_counter() - started < 5


def test_레시피가_여럿이면_첫_레시피를_꺼낸다():
    first, second = fake_recipe("첫째"), fake_recipe("둘째")

    assert find_recipe(page_with_json_ld(json.dumps(first), json.dumps(second))) == first
