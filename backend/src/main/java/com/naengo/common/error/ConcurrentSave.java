package com.naengo.common.error;

import java.sql.SQLException;

import org.hibernate.exception.ConstraintViolationException;
import org.springframework.core.NestedExceptionUtils;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.PessimisticLockingFailureException;

/**
 * 겹치는 값이 있는지 확인한 뒤 저장하기까지의 사이에 다른 요청이 같은 값을 넣은 경우를 409로 바꾼다.
 */
public final class ConcurrentSave {

	private ConcurrentSave() {
	}

	/**
	 * DB의 유니크 제약이 막은 경우와, 같은 값을 기다리던 요청끼리 교착해 DB가 한쪽을 끊은 경우(먼저 넣은 요청이 롤백될 때)를 409로
	 * 바꾼다. save는 DB에 바로 반영해야(flush) 여기서 걸린다.
	 */
	public static void duplicateToConflict(String message, Runnable save) {
		try {
			save.run();
		}
		catch (PessimisticLockingFailureException ex) {
			// 잠금 대기 시간 초과처럼 값 겹침과 상관없을 수 있는 잠금 실패는 409로 바꾸지 않는다
			if (isDeadlock(ex)) {
				throw new ConflictException(message);
			}
			throw ex;
		}
		catch (DataIntegrityViolationException ex) {
			if (isUniqueViolation(ex)) {
				throw new ConflictException(message);
			}
			throw ex;
		}
	}

	// MySQL 교착은 오류 코드 1213, SQLState 40001이다
	private static boolean isDeadlock(PessimisticLockingFailureException ex) {
		return NestedExceptionUtils.getMostSpecificCause(ex) instanceof SQLException sql
				&& (sql.getErrorCode() == 1213 || "40001".equals(sql.getSQLState()));
	}

	private static boolean isUniqueViolation(DataIntegrityViolationException ex) {
		for (Throwable cause = ex; cause != null; cause = cause.getCause()) {
			if (cause instanceof ConstraintViolationException violation) {
				return violation.getKind() == ConstraintViolationException.ConstraintKind.UNIQUE;
			}
		}
		return false;
	}

}
