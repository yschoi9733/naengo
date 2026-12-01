package com.naengo.common.error;

/**
 * 검증 애너테이션으로 잡을 수 없는 요청 값 오류(400). 예: 한 요청 안에서 이름이 겹친다.
 */
public class InvalidRequestException extends RuntimeException {

	public InvalidRequestException(String message) {
		super(message);
	}

}
