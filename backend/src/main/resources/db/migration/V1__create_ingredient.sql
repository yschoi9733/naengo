-- 재료 표준 사전. 이름은 글자 그대로 비교한다(utf8mb4_0900_bin) — 대소문자나 표기 차이를 맞추는 일은 AI 서버가 한다
CREATE TABLE ingredient (
    id   BIGINT      NOT NULL AUTO_INCREMENT,
    name VARCHAR(50) NOT NULL COLLATE utf8mb4_0900_bin,
    PRIMARY KEY (id),
    UNIQUE KEY uk_ingredient_name (name)
);

-- 재료를 부르는 모든 이름(표준 이름도 함께 넣는다). 표준 이름과 다른 이름이 모든 재료를 통틀어 겹치지 않게 이름을 기본 키로 둔다
CREATE TABLE ingredient_name (
    name          VARCHAR(50) NOT NULL COLLATE utf8mb4_0900_bin,
    ingredient_id BIGINT      NOT NULL,
    PRIMARY KEY (name),
    CONSTRAINT fk_ingredient_name_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredient (id)
);

-- 알레르기 코드는 Java 열거형(Allergen)의 이름을 그대로 저장한다
CREATE TABLE ingredient_allergen (
    ingredient_id BIGINT      NOT NULL,
    allergen      VARCHAR(30) NOT NULL,
    PRIMARY KEY (ingredient_id, allergen),
    CONSTRAINT fk_ingredient_allergen_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredient (id)
);
