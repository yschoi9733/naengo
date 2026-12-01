package com.naengo.common.error;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.testcontainers.junit.jupiter.Testcontainers;

import com.naengo.TestcontainersConfiguration;
import com.naengo.common.security.InternalApiProperties;

/**
 * 스프링 MVC가 내는 오류도 본문이 {"message": "..."} 하나인지.
 */
@Testcontainers(disabledWithoutDocker = true)
@Import(TestcontainersConfiguration.class)
@SpringBootTest
@AutoConfigureMockMvc
class ErrorResponseApiTests {

	@Autowired
	MockMvcTester mvc;

	@Autowired
	InternalApiProperties internalApi;

	@Test
	void 없는_웹_주소는_404() {
		assertThat(mvc.get().uri("/api/v1/nothing")).hasStatus(HttpStatus.NOT_FOUND)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청한 주소를 찾을 수 없습니다."}
					""");
	}

	@Test
	void 받지_않는_요청_방식은_405() {
		assertThat(mvc.delete().uri("/internal/v1/ingredients").header("X-Internal-Token", internalApi.token()))
			.hasStatus(HttpStatus.METHOD_NOT_ALLOWED)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "이 주소에서 받지 않는 요청 방식입니다."}
					""");
	}

	@Test
	void JSON이_깨진_본문은_400() {
		assertThat(mvc.post()
			.uri("/internal/v1/ingredients")
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content("{\"name\": "))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청 본문을 읽을 수 없습니다. JSON 형식과 값을 확인해 주세요."}
					""");
	}

	@Test
	void 주소의_값_형식이_틀리면_400() {
		assertThat(mvc.post()
			.uri("/internal/v1/ingredients/abc/aliases")
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content("{\"name\": \"파\"}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청 형식이 맞지 않습니다."}
					""");
	}

	@Test
	void 검증에_걸리면_검증_애너테이션의_문구를_돌려준다() {
		assertThat(mvc.post()
			.uri("/internal/v1/ingredients")
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content("{\"name\": \"" + "가".repeat(51) + "\", \"allergens\": []}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "재료 이름은 50자 이하로 적어 주세요."}
					""");
	}

}
