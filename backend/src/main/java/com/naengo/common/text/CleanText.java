package com.naengo.common.text;

import java.text.Normalizer;

/**
 * 웹 페이지에서 가져온 글에 섞이는 보이지 않는 차이를 없앤다. 요청 레코드가 검증 전에 부르므로 null은 null로 돌려준다.
 */
public final class CleanText {

	/** 짝 없는 서러게이트(JSON의 "\uD800" 등)가 없는 글. 있으면 DB에 다른 글자(?)로 들어간다. */
	public static final String NO_BROKEN_CHARACTER = "\\P{Cs}*";

	private CleanText() {
	}

	/**
	 * 유니코드 조합을 NFC로 맞추고 앞뒤의 공백·제어·서식 문자를 뺀다. 가운데는 그대로 둔다.
	 */
	public static String of(String raw) {
		return raw == null ? null : stripEdgeBlanks(Normalizer.normalize(raw, Normalizer.Form.NFC));
	}

	/**
	 * of처럼 앞뒤를 다듬되 NFC로는 바꾸지 않는다. 주소처럼 글자를 바꾸면 다른 값이 되는 글에 쓴다.
	 */
	public static String strip(String raw) {
		return raw == null ? null : stripEdgeBlanks(raw);
	}

	// String.strip()이 지우지 않는 것도 앞뒤에서 뺀다 — 웹 페이지에서 가져온 글에 붙는 줄바꿈 없는 공백(&nbsp;, U+00A0)과 폭 없는
	// 공백·서식 문자(U+200B, U+FEFF, U+2060 등). 남겨 두면 재료 이름 "대파"와 겉보기에 같은 이름이 따로 저장되는 일이 생긴다.
	// 정규식 대신 앞뒤에서 한 글자씩 보는 것은, 가운데에 긴 공백이 든 글에서 정규식이 제곱 시간을 쓰기 때문이다
	private static String stripEdgeBlanks(String value) {
		int start = 0;
		int end = value.length();
		while (start < end && isEdgeBlank(value.codePointAt(start))) {
			start += Character.charCount(value.codePointAt(start));
		}
		while (end > start && isEdgeBlank(value.codePointBefore(end))) {
			end -= Character.charCount(value.codePointBefore(end));
		}
		return value.substring(start, end);
	}

	private static boolean isEdgeBlank(int codePoint) {
		return switch (Character.getType(codePoint)) {
			case Character.SPACE_SEPARATOR, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR, Character.CONTROL,
					Character.FORMAT ->
				true;
			default -> false;
		};
	}

}
