package com.naengo.common.error;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ResponseStatus;

/**
 * 이미 있는 데이터와 부딪쳐 처리할 수 없는 요청(409). 예: 이미 쓰인 재료 이름. 본문은 GlobalExceptionHandler가 쓰고,
 * {@code @ResponseStatus}는 요청이 JSON을 받지 않아 본문을 못 쓸 때도 이 상태 코드로 나가게 한다(이 패키지의 예외 셋이 같다).
 */
@ResponseStatus(HttpStatus.CONFLICT)
public class ConflictException extends RuntimeException {

	public ConflictException(String message) {
		super(message);
	}

}
