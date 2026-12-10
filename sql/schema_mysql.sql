-- =============================================================
-- 食安慧眼 · 食堂食材新鲜度检测平台 —— MySQL 8.0 建表脚本
-- 与 app.py 中的 SQLAlchemy 模型一一对应（User / Batch / Record）
-- 执行：mysql -u root -p < sql\schema_mysql.sql
-- 注意：脚本会先删除同名表，仅在初始化或重建时使用
-- =============================================================

CREATE DATABASE IF NOT EXISTS `shian`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `shian`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS `record`;
DROP TABLE IF EXISTS `batch`;
DROP TABLE IF EXISTS `user`;

SET FOREIGN_KEY_CHECKS = 1;

-- -------------------------------------------------------------
-- 1. 用户表：平台登录账号，role 区分管理员与检验员
-- -------------------------------------------------------------
CREATE TABLE `user` (
  `id`            INT           NOT NULL AUTO_INCREMENT COMMENT '主键',
  `username`      VARCHAR(64)   NOT NULL                COMMENT '登录名',
  `password_hash` VARCHAR(255)  NOT NULL                COMMENT '加盐哈希后的口令（werkzeug pbkdf2）',
  `role`          VARCHAR(32)   DEFAULT '检验员'         COMMENT '角色：管理员 / 检验员',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_user_username` (`username`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = '平台用户';

-- -------------------------------------------------------------
-- 2. 批次表：一次到货验收对应一条批次，记录供应商与到货日期
-- -------------------------------------------------------------
CREATE TABLE `batch` (
  `id`           INT           NOT NULL AUTO_INCREMENT COMMENT '主键',
  `code`         VARCHAR(64)   NOT NULL                COMMENT '批次号，如 20261120-001',
  `supplier`     VARCHAR(64)   NOT NULL                COMMENT '供应商名称',
  `food`         VARCHAR(32)   NOT NULL                COMMENT '食材种类：apple/banana/tomato 等',
  `arrival_date` DATE          NOT NULL                COMMENT '到货日期',
  `quantity`     INT           DEFAULT 0               COMMENT '到货件数',
  `note`         VARCHAR(255)  DEFAULT ''              COMMENT '备注',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_batch_code` (`code`),
  KEY `ix_batch_arrival` (`arrival_date`),
  KEY `ix_batch_food` (`food`)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = '到货批次';

-- -------------------------------------------------------------
-- 3. 检测记录表：每次拍照检测一条记录，含置信度、判定、复核与热力图路径
-- -------------------------------------------------------------
CREATE TABLE `record` (
  `id`             INT           NOT NULL AUTO_INCREMENT COMMENT '主键',
  `batch_id`       INT           NOT NULL                COMMENT '所属批次，外键 → batch.id',
  `food`           VARCHAR(32)   NOT NULL                COMMENT '食材种类',
  `label`          VARCHAR(64)   NOT NULL                COMMENT '模型判定类别，如 tomato_rotten',
  `confidence`     FLOAT         NOT NULL                COMMENT '模型置信度 0–1',
  `status`         VARCHAR(16)   NOT NULL                COMMENT '判定结果：合格 / 不合格 / 待复核',
  `reviewed_label` VARCHAR(64)   DEFAULT NULL            COMMENT '人工复核后的类别',
  `reviewer`       VARCHAR(64)   DEFAULT NULL            COMMENT '复核人',
  `operator`       VARCHAR(64)   NOT NULL                COMMENT '检验员（操作人）',
  `image_path`     VARCHAR(255)  NOT NULL                COMMENT '原图相对路径',
  `cam_path`       VARCHAR(255)  DEFAULT NULL            COMMENT 'Grad-CAM 热力图相对路径',
  `created_at`     DATETIME      DEFAULT CURRENT_TIMESTAMP COMMENT '检测时间',
  PRIMARY KEY (`id`),
  KEY `ix_record_created` (`created_at`),
  KEY `ix_record_status` (`status`),
  KEY `ix_record_batch` (`batch_id`),
  CONSTRAINT `fk_record_batch` FOREIGN KEY (`batch_id`)
    REFERENCES `batch` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = '检测记录（台账）';

-- -------------------------------------------------------------
-- 4. 建表后校验：应返回 user / batch / record 三张表
-- -------------------------------------------------------------
SHOW TABLES;
