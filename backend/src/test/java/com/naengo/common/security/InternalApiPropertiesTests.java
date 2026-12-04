package com.naengo.common.security;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;

class InternalApiPropertiesTests {

	@Test
	void 문자열로_바꿔도_토큰_값을_드러내지_않는다() {
		assertThat(new InternalApiProperties("secret-token")).hasToString("InternalApiProperties[token=****]");
	}

}
