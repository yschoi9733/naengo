package com.naengo.common.text;

import java.text.Normalizer;

/**
 * 웹 페이지에서 긁은 글에 섞이는 보이지 않는 차이를 없앤다.
 */
public final class CleanText {

	/** 짝 없는 서러게이트(JSON의 "\uD800" 등)가 없는 글. 있으면 DB에 다른 글자(?)로 들어간다. */
	public static final String NO_BROKEN_CHARACTER = "\\P{Cs}*";

	private CleanText() {
	}

	/**
	 * 유니코드 조합을 NFC로 맞추고 앞뒤 공백을 뺀다. 가운데 공백은 그대로 둔다. null은 null로 돌려준다.
	 */
	public static String of(String raw) {
		return raw == null ? null : stripEdgeBlanks(Normalizer.normalize(raw, Normalizer.Form.NFC));
	}

	// String.strip()이 지우지 않는 것도 앞뒤에서 뺀다 — 웹 페이지에서 긁은 이름에 붙는 줄바꿈 없는 공백(&nbsp;, U+00A0)과 폭 없는
	// 공백·서식 문자(U+200B, U+FEFF, U+2060 등). 남겨 두면 "대파"와 겉보기에 같은 이름이 따로 저장된다. 정규식 대신 앞뒤에서 한
	// 글자씩 보는 것은, 가운데에 긴 공백이 든 이름에서 정규식이 제곱 시간을 쓰기 때문이다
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
