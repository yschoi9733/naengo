package com.naengo.common.security;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.ApplicationContext;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.testcontainers.junit.jupiter.Testcontainers;

import com.naengo.TestcontainersConfiguration;

@Testcontainers(disabledWithoutDocker = true)
@Import(TestcontainersConfiguration.class)
@SpringBootTest
@AutoConfigureMockMvc
class InternalApiSecurityTests {

	private static final String UNAUTHORIZED = """
			{"message": "내부 API 토큰이 없거나 맞지 않습니다."}
			""";

	@Autowired
	MockMvcTester mvc;

	@Autowired
	InternalApiProperties internalApi;

	@Autowired
	ApplicationContext context;

	@Test
	void 내부_API는_토큰이_없으면_401() {
		assertThat(mvc.get().uri("/internal/v1/ingredients")).hasStatus(HttpStatus.UNAUTHORIZED)
			.hasHeader(HttpHeaders.WWW_AUTHENTICATE, "X-Internal-Token")
			.bodyJson()
			.isStrictlyEqualTo(UNAUTHORIZED);
	}

	@Test
	void 내부_API는_토큰이_틀리면_401() {
		for (String wrong : new String[] { "wrong", internalApi.token() + "x", internalApi.token().substring(1), "" }) {
			assertThat(mvc.get().uri("/internal/v1/ingredients").header(InternalTokenFilter.HEADER, wrong))
				.hasStatus(HttpStatus.UNAUTHORIZED)
				.bodyJson()
				.isStrictlyEqualTo(UNAUTHORIZED);
		}
	}

	@Test
	void 내부_API는_토큰이_틀리면_컨트롤러에_닿지_않는다() {
		assertThat(mvc.post()
			.uri("/internal/v1/ingredients")
			.header(InternalTokenFilter.HEADER, "wrong")
			.contentType(MediaType.APPLICATION_JSON)
			.content("""
					{"name": "토큰 확인용 재료", "allergens": []}
					""")).hasStatus(HttpStatus.UNAUTHORIZED);
		assertThat(mvc.get().uri("/internal/v1/ingredients").header(InternalTokenFilter.HEADER, internalApi.token()))
			.hasStatusOk()
			.bodyJson()
			.extractingPath("$[?(@.name == '토큰 확인용 재료')]")
			.asArray()
			.isEmpty();
	}

	@Test
	void 내부_API는_토큰이_맞으면_받는다() {
		assertThat(mvc.get().uri("/internal/v1/ingredients").header(InternalTokenFilter.HEADER, internalApi.token()))
			.hasStatusOk();
	}

	@Test
	void 토큰이_맞아도_없는_내부_주소는_404_message() {
		assertThat(mvc.get().uri("/internal/v1/nothing").header(InternalTokenFilter.HEADER, internalApi.token()))
			.hasStatus(HttpStatus.NOT_FOUND)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "요청한 주소를 찾을 수 없습니다."}
					""");
	}

	@Test
	void 웹_API와_상태_확인은_토큰_없이_부를_수_있다() {
		assertThat(mvc.get().uri("/api/v1/allergens")).hasStatusOk();
		assertThat(mvc.get().uri("/actuator/health")).hasStatusOk();
	}

	@Test
	void 스프링_시큐리티의_임시_사용자와_비밀번호를_만들지_않는다() {
		assertThat(context.getBeanNamesForType(UserDetailsService.class)).isEmpty();
	}

}
