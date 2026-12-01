package com.naengo.common.error;

import java.util.Collection;
import java.util.Comparator;
import java.util.Objects;

import org.springframework.context.MessageSourceResolvable;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.validation.FieldError;
import org.springframework.web.ErrorResponseException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

import lombok.extern.slf4j.Slf4j;

/**
 * 컨트롤러까지 온 요청의 오류를 모두 {"message": "..."}로 돌려준다. 스프링 MVC가 내는 오류(없는 주소 404, 받지 않는 요청 방식
 * 405, 읽을 수 없는 본문 400 등)는 ResponseEntityExceptionHandler가 상태 코드를 정하고, 본문만 여기서 바꾼다.
 * 컨트롤러에 닿기 전에 나는 오류는 내부 토큰 401이면 보안 설정이, 그 밖이면 MessageOnlyErrorAttributes가 같은 모양으로 쓴다.
 */
@Slf4j
@RestControllerAdvice
class GlobalExceptionHandler extends ResponseEntityExceptionHandler {

	@ExceptionHandler(InvalidRequestException.class)
	ResponseEntity<ErrorResponse> handleInvalidRequest(InvalidRequestException ex) {
		return error(HttpStatus.BAD_REQUEST, ex.getMessage());
	}

	@ExceptionHandler(NotFoundException.class)
	ResponseEntity<ErrorResponse> handleNotFound(NotFoundException ex) {
		return error(HttpStatus.NOT_FOUND, ex.getMessage());
	}

	@ExceptionHandler(ConflictException.class)
	ResponseEntity<ErrorResponse> handleConflict(ConflictException ex) {
		return error(HttpStatus.CONFLICT, ex.getMessage());
	}

	// 보안 예외는 스프링 시큐리티의 필터가 401·403으로 바꾸도록 그대로 넘긴다. 아래 Exception 처리기가 500으로 삼키지 않게 한다
	@ExceptionHandler({ AccessDeniedException.class, AuthenticationException.class })
	void rethrowSecurityException(RuntimeException ex) {
		throw ex;
	}

	@ExceptionHandler(Exception.class)
	ResponseEntity<ErrorResponse> handleUnexpected(Exception ex) {
		log.error("처리하지 못한 예외", ex);
		return error(HttpStatus.INTERNAL_SERVER_ERROR, ErrorMessages.forStatus(HttpStatus.INTERNAL_SERVER_ERROR));
	}

	@Override
	protected ResponseEntity<Object> handleMethodArgumentNotValid(MethodArgumentNotValidException ex,
			HttpHeaders headers, HttpStatusCode status, WebRequest request) {
		return handleExceptionInternal(ex, firstMessage(ex.getBindingResult().getAllErrors(), status), headers,
				status, request);
	}

	@Override
	protected ResponseEntity<Object> handleHandlerMethodValidationException(HandlerMethodValidationException ex,
			HttpHeaders headers, HttpStatusCode status, WebRequest request) {
		return handleExceptionInternal(ex, firstMessage(ex.getAllErrors(), status), headers, status, request);
	}

	@Override
	protected ResponseEntity<Object> handleHttpMessageNotReadable(HttpMessageNotReadableException ex,
			HttpHeaders headers, HttpStatusCode status, WebRequest request) {
		return handleExceptionInternal(ex, new ErrorResponse("요청 본문을 읽을 수 없습니다. JSON 형식과 값을 확인해 주세요."),
				headers, status, request);
	}

	// 직접 던진 ResponseStatusException의 이유는 사용자가 읽을 문구로 보고 그대로 쓴다. 스프링 MVC가 내는 오류의 설명은 영어라
	// 쓰지 않는다
	@Override
	protected ResponseEntity<Object> handleErrorResponseException(ErrorResponseException ex, HttpHeaders headers,
			HttpStatusCode status, WebRequest request) {
		String reason = ex instanceof ResponseStatusException statusException ? statusException.getReason() : null;
		return handleExceptionInternal(ex, reason != null ? new ErrorResponse(reason) : null, headers, status,
				request);
	}

	@Override
	protected ResponseEntity<Object> handleExceptionInternal(Exception ex, Object body, HttpHeaders headers,
			HttpStatusCode statusCode, WebRequest request) {
		Object errorBody = body instanceof ErrorResponse ? body : new ErrorResponse(ErrorMessages.forStatus(statusCode));
		return super.handleExceptionInternal(ex, errorBody, headers, statusCode, request);
	}

	private static ResponseEntity<ErrorResponse> error(HttpStatus status, String message) {
		return ResponseEntity.status(status).body(new ErrorResponse(message));
	}

	// 검증 오류가 여럿이면 하나만 돌려준다. 검증기는 오류를 순서 없이 모으니, 요청마다 같은 문구가 나가게 필드 이름 순으로 고른다
	private static ErrorResponse firstMessage(Collection<? extends MessageSourceResolvable> errors,
			HttpStatusCode status) {
		return new ErrorResponse(errors.stream()
			.sorted(Comparator.comparing(
					(MessageSourceResolvable error) -> error instanceof FieldError field ? field.getField() : ""))
			.map(MessageSourceResolvable::getDefaultMessage)
			.filter(Objects::nonNull)
			.findFirst()
			.orElse(ErrorMessages.forStatus(status)));
	}

}
