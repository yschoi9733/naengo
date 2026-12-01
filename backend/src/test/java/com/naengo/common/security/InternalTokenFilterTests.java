package com.naengo.common.security;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

/**
 * 내부 토큰이 없거나 쓸 수 없는 글자가 있으면 필터를 만들지 못해 서버가 뜨지 않는다. application.yml은 환경변수가 없을 때 빈 값을
 * 넘긴다.
 */
class InternalTokenFilterTests {

	@ParameterizedTest
	@NullAndEmptySource
	@ValueSource(strings = { "  ", "내부토큰", "a b", "ab\\cd", "ab$cd", "ab#cd", "ab\"cd", "ab'cd" })
	void 비었거나_쓸_수_없는_글자가_있는_토큰이면_만들지_않는다(String token) {
		assertThatThrownBy(() -> new InternalTokenFilter(token)).isInstanceOf(IllegalStateException.class)
			.hasMessageStartingWith("INTERNAL_API_TOKEN이 비어 있거나 쓸 수 없는 글자가 있다");
	}

	@Test
	void 오류_문구에_토큰_값을_넣지_않는다() {
		assertThatThrownBy(() -> new InternalTokenFilter("거의맞는비밀값123")).message().doesNotContain("거의맞는비밀값123");
	}

	@Test
	void 영문_숫자와_정한_기호로만_된_토큰은_받는다() {
		assertThatCode(() -> new InternalTokenFilter("Ab9._~+/=-")).doesNotThrowAnyException();
	}

}
