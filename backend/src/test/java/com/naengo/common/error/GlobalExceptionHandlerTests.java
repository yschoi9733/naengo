package com.naengo.common.error;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/**
 * 지금 있는 API로는 던질 일이 없는 예외를 처리기만 붙여 본다(DB 없이 돈다).
 */
class GlobalExceptionHandlerTests {

	private final MockMvcTester mvc = MockMvcTester.create(MockMvcBuilders.standaloneSetup(new ThrowingController())
		.setControllerAdvice(new GlobalExceptionHandler())
		.build());

	@Test
	void 보안_예외는_500으로_바꾸지_않고_스프링_시큐리티로_넘긴다() {
		// 디스패처 서블릿 밖으로 나가면 ServletException에 싸이고, 스프링 시큐리티의 ExceptionTranslationFilter가 원인을 꺼내 처리한다
		assertThat(mvc.get().uri("/access-denied")).hasFailed()
			.failure()
			.hasCauseInstanceOf(AccessDeniedException.class);
	}

	@Test
	void ResponseStatusException에_적은_이유를_문구로_쓴다() {
		assertThat(mvc.get().uri("/status-with-reason")).hasStatus(HttpStatus.FORBIDDEN)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "이 냉장고를 볼 권한이 없습니다."}
					""");
		assertThat(mvc.get().uri("/status-without-reason")).hasStatus(HttpStatus.FORBIDDEN)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "이 요청을 처리할 권한이 없습니다."}
					""");
	}

	@Test
	void 처리하지_못한_예외는_500과_안내_문구() {
		assertThat(mvc.get().uri("/unexpected")).hasStatus(HttpStatus.INTERNAL_SERVER_ERROR)
			.bodyJson()
			.isStrictlyEqualTo("""
					{"message": "잠시 후 다시 시도해 주세요."}
					""");
	}

	@RestController
	static class ThrowingController {

		@GetMapping("/access-denied")
		void accessDenied() {
			throw new AccessDeniedException("거부");
		}

		@GetMapping("/status-with-reason")
		void statusWithReason() {
			throw new ResponseStatusException(HttpStatus.FORBIDDEN, "이 냉장고를 볼 권한이 없습니다.");
		}

		@GetMapping("/status-without-reason")
		void statusWithoutReason() {
			throw new ResponseStatusException(HttpStatus.FORBIDDEN);
		}

		@GetMapping("/unexpected")
		void unexpected() {
			throw new IllegalStateException("예상하지 못한 오류");
		}

	}

}
