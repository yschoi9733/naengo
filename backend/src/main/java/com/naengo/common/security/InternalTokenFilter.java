package com.naengo.common.security;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.regex.Pattern;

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

	// 헤더 값은 바이트 그대로 글자로 읽히고(ISO-8859-1), 맨 위 .env는 bootRun(properties 문법)과 compose(dotenv 문법)가 따로 읽는다.
	// 세 곳이 모두 같게 읽는 글자만 받는다
	private static final Pattern ALLOWED = Pattern.compile("[A-Za-z0-9._~+/=-]+");

	private final byte[] expected;

	InternalTokenFilter(String token) {
		// 오류 문구에 값을 넣지 않는다 — 시작 실패 로그에 비밀 값이 남는다
		if (token == null || !ALLOWED.matcher(token).matches()) {
			throw new IllegalStateException("INTERNAL_API_TOKEN이 비어 있거나 쓸 수 없는 글자가 있다 — 영문·숫자와 . _ ~ + / = - 만 쓴다. "
					+ "./gradlew bootRun은 레포 맨 위 .env에서 읽고, IDE나 jar로 띄울 때는 환경변수로 넘긴다");
		}
		this.expected = token.getBytes(StandardCharsets.US_ASCII);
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

	// 인증을 세션 등에 저장하지 않으므로, 비동기 응답(SSE 등)이 다시 디스패치될 때도 다시 돌아 인증을 넣는다
	@Override
	protected boolean shouldNotFilterAsyncDispatch() {
		return false;
	}

}
