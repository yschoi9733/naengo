package com.naengo.common.error;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.Map;

import jakarta.servlet.RequestDispatcher;

import org.junit.jupiter.api.Test;
import org.springframework.boot.web.error.ErrorAttributeOptions;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.context.request.ServletWebRequest;

/**
 * /error로 넘어온 오류의 본문. MockMvc는 /error로 넘기지 않아서 따로 본다.
 */
class MessageOnlyErrorAttributesTests {

	@Test
	void 보안_필터가_막은_403도_message_하나만_돌려준다() {
		MockHttpServletRequest request = new MockHttpServletRequest("POST", "/error");
		request.setAttribute(RequestDispatcher.ERROR_STATUS_CODE, 403);
		request.setAttribute(RequestDispatcher.ERROR_REQUEST_URI, "/api/v1/allergens");

		Map<String, Object> attributes = new MessageOnlyErrorAttributes()
			.getErrorAttributes(new ServletWebRequest(request), ErrorAttributeOptions.defaults());

		assertThat(attributes).containsExactly(Map.entry("message", "이 요청을 처리할 권한이 없습니다."));
	}

	@Test
	void 상태_코드가_없으면_500_문구를_쓴다() {
		Map<String, Object> attributes = new MessageOnlyErrorAttributes().getErrorAttributes(
				new ServletWebRequest(new MockHttpServletRequest("GET", "/error")), ErrorAttributeOptions.defaults());

		assertThat(attributes).containsExactly(Map.entry("message", "잠시 후 다시 시도해 주세요."));
	}

}
