package com.naengo.common.security;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * 서버 사이 내부 API(/internal/**)를 부르는 쪽이 X-Internal-Token 헤더에 싣는 토큰. 값은 환경변수 INTERNAL_API_TOKEN으로 받는다.
 * 값은 InternalTokenFilter가 확인한다 — 설정 바인딩에서 검증하면 스프링 부트가 시작 실패 보고에 토큰 값을 그대로 찍는다.
 */
@ConfigurationProperties("naengo.internal-api")
public record InternalApiProperties(String token) {

	// record가 만드는 toString은 값을 그대로 넣어, 로그나 테스트 실패 메시지로 토큰이 샌다
	@Override
	public String toString() {
		return "InternalApiProperties[token=****]";
	}

}
