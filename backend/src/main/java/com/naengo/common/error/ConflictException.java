package com.naengo.common.error;

/**
 * 이미 있는 데이터와 부딪쳐 처리할 수 없는 요청(409). 예: 이미 쓰인 재료 이름.
 */
public class ConflictException extends RuntimeException {

	public ConflictException(String message) {
		super(message);
	}

}
