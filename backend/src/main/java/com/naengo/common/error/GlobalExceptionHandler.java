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
import org.springframework.validation.FieldError;
import org.springframework.web.ErrorResponseException;
import org.springframework.web.HttpMediaTypeNotAcceptableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.RequestAttributes;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;
import org.springframework.web.util.WebUtils;

/**
 * 컨트롤러까지 온 요청의 오류를 {"message": "..."}로 돌려준다. 스프링 MVC가 내는 오류(없는 주소 404, 받지 않는 요청 방식 405,
 * 읽을 수 없는 본문 400 등)는 ResponseEntityExceptionHandler가 상태 코드를 정하고, 본문만 여기서 바꾼다.
 * 여기서 처리하지 않는 예외(예상하지 못한 오류, 보안 예외, @ResponseStatus 예외)는 일부러 잡지 않는다. 스프링 시큐리티와 스프링 부트가
 * 상태 코드를 정해 /error로 넘기고, MessageOnlyErrorAttributes가 같은 모양으로 쓴다. 내부 토큰 401은 보안 설정이 직접 쓴다.
 */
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
		// 받을 수 있는 형식에 JSON이 없으면(406) 본문을 쓸 수 없으니 비워 둔다. super에 null을 넘기면 스프링이 영어 ProblemDetail을
		// 채워 보낸다
		if (ex instanceof HttpMediaTypeNotAcceptableException) {
			return ResponseEntity.status(statusCode).headers(headers).build();
		}
		// super는 본문이 없을 때만 500의 원인 예외를 요청에 남겨 관측 지표가 그 예외를 보게 한다. 여기서는 늘 본문을 채우니 직접 남긴다
		if (statusCode.is5xxServerError()) {
			request.setAttribute(WebUtils.ERROR_EXCEPTION_ATTRIBUTE, ex, RequestAttributes.SCOPE_REQUEST);
		}
		Object errorBody = body instanceof ErrorResponse ? body : new ErrorResponse(ErrorMessages.forStatus(statusCode));
		return super.handleExceptionInternal(ex, errorBody, headers, statusCode, request);
	}

	private static ResponseEntity<ErrorResponse> error(HttpStatus status, String message) {
		return ResponseEntity.status(status).body(new ErrorResponse(message));
	}

	// 검증 오류가 여럿이면 하나만 돌려준다. 검증기는 오류를 순서 없이 모으니, 요청마다 같은 문구가 나가게 필드 이름 순, 같으면
	// 문구 순으로 고른다
	private static ErrorResponse firstMessage(Collection<? extends MessageSourceResolvable> errors,
			HttpStatusCode status) {
		return new ErrorResponse(errors.stream()
			.sorted(Comparator
				.comparing((MessageSourceResolvable error) -> error instanceof FieldError field ? field.getField() : "")
				.thenComparing(MessageSourceResolvable::getDefaultMessage,
						Comparator.nullsLast(Comparator.naturalOrder())))
			.map(MessageSourceResolvable::getDefaultMessage)
			.filter(Objects::nonNull)
			.findFirst()
			.orElse(ErrorMessages.forStatus(status)));
	}

}
