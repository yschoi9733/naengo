package com.naengo.common.error;

import java.util.Map;

import jakarta.servlet.RequestDispatcher;

import org.springframework.boot.web.error.ErrorAttributeOptions;
import org.springframework.boot.webmvc.error.DefaultErrorAttributes;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestAttributes;
import org.springframework.web.context.request.WebRequest;

/**
 * 컨트롤러에 닿기 전에 난 오류(보안 필터가 CSRF 확인으로 막은 403 등)는 스프링 부트의 /error가 본문을 쓴다. 그 본문도
 * {"message": "..."} 하나로 맞춘다.
 */
@Component
class MessageOnlyErrorAttributes extends DefaultErrorAttributes {

	@Override
	public Map<String, Object> getErrorAttributes(WebRequest webRequest, ErrorAttributeOptions options) {
		// 상태 코드가 없거나 알 수 없는 값이면 /error 응답(BasicErrorController)과 같이 500으로 본다
		Object status = webRequest.getAttribute(RequestDispatcher.ERROR_STATUS_CODE, RequestAttributes.SCOPE_REQUEST);
		HttpStatus resolved = status instanceof Integer value ? HttpStatus.resolve(value) : null;
		return Map.of("message",
				ErrorMessages.forStatus(resolved != null ? resolved : HttpStatus.INTERNAL_SERVER_ERROR));
	}

}
