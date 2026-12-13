-- 레시피 원본. 출처 사이트와 그 사이트의 레시피 번호로 레시피를 가리키므로 둘은 글자 그대로 비교한다(utf8mb4_0900_bin).
-- 시각은 UTC로 넣는다
CREATE TABLE recipe (
    id               BIGINT        NOT NULL AUTO_INCREMENT,
    source           VARCHAR(50)   NOT NULL COLLATE utf8mb4_0900_bin,
    source_recipe_id VARCHAR(100)  NOT NULL COLLATE utf8mb4_0900_bin,
    source_url       VARCHAR(1000) NOT NULL,
    name             VARCHAR(100)  NOT NULL,
    servings         INT           NULL,
    cook_minutes     INT           NULL,
    created_at       DATETIME(6)   NOT NULL,
    updated_at       DATETIME(6)   NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_recipe_source (source, source_recipe_id)
);

-- 재료 줄. name은 화면에 보일 이름("다진 마늘")이고, 같은 재료가 한 레시피에 여러 번 나와도 된다
CREATE TABLE recipe_ingredient (
    recipe_id     BIGINT       NOT NULL,
    position      INT          NOT NULL,
    ingredient_id BIGINT       NOT NULL,
    name          VARCHAR(100) NOT NULL,
    amount        VARCHAR(100) NULL,
    PRIMARY KEY (recipe_id, position),
    CONSTRAINT fk_recipe_ingredient_recipe FOREIGN KEY (recipe_id) REFERENCES recipe (id),
    CONSTRAINT fk_recipe_ingredient_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredient (id)
);

CREATE TABLE recipe_step (
    recipe_id   BIGINT        NOT NULL,
    position    INT           NOT NULL,
    description VARCHAR(1000) NOT NULL,
    PRIMARY KEY (recipe_id, position),
    CONSTRAINT fk_recipe_step_recipe FOREIGN KEY (recipe_id) REFERENCES recipe (id)
);
