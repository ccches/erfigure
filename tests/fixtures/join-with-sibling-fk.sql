-- 夹具：同一对实体之间「m:n 中间表」与「普通 1:n 外键」共存。
--
-- 场景来源：一份真实项目里的「家庭 ─加入─ 用户」（family_member，复合唯一键）
-- 与「家庭.creator_id → 用户」（1:n）连的是同一对实体。
--
-- 锁死的 bug：build_detail 早先按 frozenset(a, b) 给联系配对中间表，
-- 两条菱形都命中了 family_member，把「成员ID / 加入时间」重复挂到 1:n 那颗
-- 「创建」菱形上（图里同一组属性出现两次，且有一次挂在语义不相干的联系下）。

CREATE TABLE `app_user` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '用户ID',
  `name` varchar(50) NOT NULL COMMENT '姓名',
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '用户';

CREATE TABLE `family` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '家庭ID',
  `name` varchar(100) NOT NULL COMMENT '家庭名称',
  `creator_id` bigint NOT NULL COMMENT '创建者',
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_family_creator` FOREIGN KEY (`creator_id`) REFERENCES `app_user` (`id`)
) ENGINE = InnoDB COMMENT = '家庭';

CREATE TABLE `family_member` (
  `family_id` bigint NOT NULL COMMENT '家庭',
  `user_id` bigint NOT NULL COMMENT '用户',
  `join_time` datetime NOT NULL COMMENT '加入时间',
  PRIMARY KEY (`family_id`, `user_id`),
  CONSTRAINT `fk_fm_family` FOREIGN KEY (`family_id`) REFERENCES `family` (`id`),
  CONSTRAINT `fk_fm_user` FOREIGN KEY (`user_id`) REFERENCES `app_user` (`id`)
) ENGINE = InnoDB COMMENT = '家庭成员';
