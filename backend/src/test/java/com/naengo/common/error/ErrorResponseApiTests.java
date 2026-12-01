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
	void JSON을_받지_않는_요청은_본문_없이_406() {
		assertThat(mvc.get().uri("/api/v1/allergens").accept(MediaType.parseMediaType("text/csv")))
			.hasStatus(HttpStatus.NOT_ACCEPTABLE)
			.body()
			.isEmpty();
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
			.content("{\"name\": \" \", \"allergens\": []}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "재료의 표준 이름을 적어 주세요."}
					""");
	}

	@Test
	void 검증_오류가_여럿이면_필드_이름_순으로_첫_문구를_돌려준다() {
		// allergens가 name보다 앞이다
		assertThat(mvc.post()
			.uri("/internal/v1/ingredients")
			.header("X-Internal-Token", internalApi.token())
			.contentType(MediaType.APPLICATION_JSON)
			.content("{\"name\": \" \"}"))
			.hasStatus(HttpStatus.BAD_REQUEST)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "알레르기 코드 목록을 보내 주세요. 해당하는 것이 없으면 빈 목록을 보냅니다."}
					""");
	}

}
