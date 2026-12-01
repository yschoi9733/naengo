package com.naengo.common.error;

/**
 * 모든 오류 응답의 본문. 문구는 화면에 그대로 보일 수 있으니 사용자가 읽을 말로 쓴다.
 */
public record ErrorResponse(String message) {
}
