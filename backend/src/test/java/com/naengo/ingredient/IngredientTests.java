package com.naengo.ingredient;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;

import java.text.Normalizer;
import java.time.Duration;
import java.util.List;

import org.junit.jupiter.api.Test;

import com.naengo.common.error.ConflictException;
import com.naengo.common.error.InvalidRequestException;

class IngredientTests {

	@Test
	void 이름은_앞뒤_공백을_빼고_NFC로_맞춰_저장한다() {
		String decomposed = Normalizer.normalize("대파", Normalizer.Form.NFD);

		Ingredient ingredient = Ingredient.create(" " + decomposed + "\t", List.of(" 파 "), List.of());

		assertThat(ingredient.getName()).isEqualTo("대파");
		assertThat(ingredient.getAliases()).containsExactly("파");
		assertThat(ingredient.getNames()).containsExactlyInAnyOrder("대파", "파");
	}

	@Test
	void strip이_지우지_않는_앞뒤_공백도_뺀다() {
		// 줄바꿈 없는 공백(&nbsp;), 폭 없는 공백, BOM, 전각 공백, 줄바꿈
		Ingredient ingredient = Ingredient.create(" 대파​", List.of("﻿파　", "쪽파\n"), List.of());

		assertThat(ingredient.getNames()).containsExactly("대파", "쪽파", "파");
		assertThatThrownBy(() -> Ingredient.create("대파", List.of("대파 "), List.of()))
			.isInstanceOf(InvalidRequestException.class);
		assertThatThrownBy(() -> Ingredient.create(" ​", List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("재료 이름이 비어 있습니다.");
		// 그 밖의 보이지 않는 서식 문자(WORD JOINER, ZWJ, SOFT HYPHEN)
		assertThat(Ingredient.create("대파⁠‍­", List.of(), List.of()).getName()).isEqualTo("대파");
	}

	@Test
	void 이름이_null이어도_비었다는_오류를_낸다() {
		assertThatThrownBy(() -> Ingredient.create(null, List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("재료 이름이 비어 있습니다.");
	}

	@Test
	void 가운데에_긴_공백이_든_이름도_바로_길이_오류를_낸다() {
		String name = "가" + " ".repeat(200_000) + "나";

		assertTimeoutPreemptively(Duration.ofSeconds(2), () -> assertThatThrownBy(
				() -> Ingredient.create(name, List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("재료 이름은 50자 이하로 적어 주세요."));
	}

	@Test
	void 가운데_공백은_그대로_둔다() {
		assertThat(Ingredient.create("대 파", List.of(), List.of()).getName()).isEqualTo("대 파");
	}

	@Test
	void 한_요청_안에서_이름이_겹치면_받지_않는다() {
		assertThatThrownBy(() -> Ingredient.create("대파", List.of(" 대파"), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("요청 안에 같은 이름이 두 번 들어 있습니다: 대파");
		assertThatThrownBy(() -> Ingredient.create("대파", List.of("파", "파"), List.of()))
			.isInstanceOf(InvalidRequestException.class);
	}

	@Test
	void 앞뒤_공백을_빼면_비는_이름은_받지_않는다() {
		// 검증 애너테이션(@NotBlank)은 전각 공백을 공백으로 보지 않아 여기까지 온다
		assertThatThrownBy(() -> Ingredient.create("　", List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class);
	}

	@Test
	void 이름이_50자를_넘으면_받지_않는다() {
		assertThat(Ingredient.create("가".repeat(50), List.of(), List.of()).getName()).hasSize(50);
		assertThatThrownBy(() -> Ingredient.create("가".repeat(51), List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("재료 이름은 50자 이하로 적어 주세요.");
	}

	@Test
	void 이름_길이는_앞뒤_공백을_빼고_NFC로_맞춘_뒤_글자_수로_센다() {
		String decomposed = Normalizer.normalize("가".repeat(50), Normalizer.Form.NFD);
		assertThat(Ingredient.create(" " + decomposed + " ", List.of(), List.of()).getName()).isEqualTo("가".repeat(50));
		// 이모지는 자바 문자열 길이로 2지만 DB에는 한 글자다
		assertThat(Ingredient.create("🥬".repeat(50), List.of(), List.of()).getName()).isEqualTo("🥬".repeat(50));
	}

	@Test
	void 짝_없는_서러게이트가_든_이름은_받지_않는다() {
		assertThatThrownBy(() -> Ingredient.create("대\uD800파", List.of(), List.of()))
			.isInstanceOf(InvalidRequestException.class)
			.hasMessage("재료 이름에 깨진 글자가 있습니다.");
		assertThatThrownBy(() -> Ingredient.create("대파", List.of("파\uDC00"), List.of()))
			.isInstanceOf(InvalidRequestException.class);
	}

	@Test
	void 이름은_정렬된_순서로_든다() {
		// DB에 이름 행을 넣는 순서가 요청마다 같아야 이름이 겹치는 두 요청이 교착하지 않는다
		assertThat(Ingredient.create("파", List.of("쪽파", "대파"), List.of()).getNames())
			.containsExactly("대파", "쪽파", "파");
	}

	@Test
	void 알레르기_코드는_빈_목록도_받고_법령_순서로_돌려준다() {
		assertThat(Ingredient.create("물", List.of(), List.of()).getAllergens()).isEmpty();

		Ingredient soySauce = Ingredient.create("양조간장", List.of(),
				List.of(Allergen.WHEAT, Allergen.SOYBEAN, Allergen.WHEAT));

		assertThat(soySauce.getAllergens()).containsExactly(Allergen.SOYBEAN, Allergen.WHEAT);
	}

	@Test
	void 다른_이름은_가나다순으로_돌려준다() {
		Ingredient ingredient = Ingredient.create("대파", List.of("파", "굵은파"), List.of());

		assertThat(ingredient.getAliases()).containsExactly("굵은파", "파");
	}

	@Test
	void 다른_이름을_더하고_이미_있는_이름이면_받지_않는다() {
		Ingredient ingredient = Ingredient.create("대파", List.of("파"), List.of());

		ingredient.addAlias(" 굵은파 ");

		assertThat(ingredient.getAliases()).containsExactly("굵은파", "파");
		assertThatThrownBy(() -> ingredient.addAlias("대파")).isInstanceOf(ConflictException.class);
		assertThatThrownBy(() -> ingredient.addAlias("파")).isInstanceOf(ConflictException.class);
	}

}
