package com.naengo.common.security;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * X-Internal-Token 헤더가 내부 토큰과 같으면 서버 사이 호출로 인증한다. 다르거나 없으면 인증하지 않고 넘겨, 내부 API 필터 체인의
 * 진입점이 401을 돌려준다. 빈으로 등록하지 않는다 — 빈이면 스프링 부트가 서블릿 필터로도 걸어 모든 주소에 돈다.
 */
class InternalTokenFilter extends OncePerRequestFilter {

	static final String HEADER = "X-Internal-Token";

	private final byte[] expected;

	InternalTokenFilter(String token) {
		this.expected = token.getBytes(StandardCharsets.UTF_8);
	}

	@Override
	protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
			throws ServletException, IOException {
		String provided = request.getHeader(HEADER);
		// 받은 값을 첫 인자로 둔다 — isEqual은 첫 인자의 길이만큼 돌아서, 걸린 시간으로 토큰의 길이나 내용이 드러나지 않는다
		if (provided != null && MessageDigest.isEqual(provided.getBytes(StandardCharsets.UTF_8), expected)) {
			SecurityContext context = SecurityContextHolder.createEmptyContext();
			context.setAuthentication(UsernamePasswordAuthenticationToken.authenticated("internal-api", null, List.of()));
			SecurityContextHolder.setContext(context);
		}
		chain.doFilter(request, response);
	}

}
