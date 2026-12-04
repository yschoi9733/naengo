package com.naengo.common.error;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.test.web.servlet.assertj.MockMvcTester;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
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
	void 예상하지_못한_예외는_잡지_않고_넘긴다() {
		// 실제 서버에서는 /error로 넘어가 500과 {"message": "잠시 후 다시 시도해 주세요."}가 된다(MessageOnlyErrorAttributes)
		assertThat(mvc.get().uri("/unexpected")).hasFailed().failure().hasCauseInstanceOf(IllegalStateException.class);
	}

	@Test
	void ResponseStatus를_붙인_예외는_그_상태_코드로_나간다() {
		assertThat(mvc.get().uri("/annotated")).hasStatus(HttpStatus.FORBIDDEN);
	}

	@Test
	void JSON을_받지_않는_요청이어도_직접_만든_예외는_500이_아니라_제_상태_코드로_나간다() {
		// 처리기가 {"message"} 본문을 쓰지 못하면 예외에 붙인 @ResponseStatus로 상태 코드를 정한다
		assertThat(mvc.get().uri("/conflict").accept(MediaType.TEXT_PLAIN)).hasStatus(HttpStatus.CONFLICT);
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

		@GetMapping("/annotated")
		void annotated() {
			throw new ForbiddenException();
		}

		@GetMapping("/conflict")
		void conflict() {
			throw new ConflictException("이미 쓰인 이름입니다: 대파");
		}

	}

	@ResponseStatus(HttpStatus.FORBIDDEN)
	static class ForbiddenException extends RuntimeException {

	}

}
