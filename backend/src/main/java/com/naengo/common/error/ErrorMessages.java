package com.naengo.common.error;

import org.springframework.http.HttpStatusCode;

/**
 * 오류마다 따로 문구를 정하지 않은 경우에 상태 코드로 고르는 기본 문구.
 */
final class ErrorMessages {

	private ErrorMessages() {
	}

	static String forStatus(HttpStatusCode status) {
		return switch (status.value()) {
			case 400 -> "요청 형식이 맞지 않습니다.";
			case 401 -> "인증이 필요합니다.";
			case 403 -> "이 요청을 처리할 권한이 없습니다.";
			case 404 -> "요청한 주소를 찾을 수 없습니다.";
			case 405 -> "이 주소에서 받지 않는 요청 방식입니다.";
			case 406, 415 -> "지원하지 않는 형식입니다.";
			default -> status.is5xxServerError() ? "잠시 후 다시 시도해 주세요." : "요청을 처리하지 못했습니다.";
		};
	}

}
