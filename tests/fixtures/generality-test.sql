-- 通用性测试用的合成 schema：刻意用与示例 schema 完全不同的写法
--   ① 显式 FOREIGN KEY ... REFERENCES 约束（示例那份靠命名约定）
--   ② 复合主键的 m:n 中间表（不带代理 id）
--   ③ 反引号带 CHARACTER SET / COLLATE 的列定义
--   ④ 注释里带单引号转义

CREATE TABLE `teacher` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '教师ID',
  `name` varchar(50) NOT NULL COMMENT '姓名',
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '教师表';

CREATE TABLE `class` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '班级ID',
  `title` varchar(50) NOT NULL COMMENT 'g''rade 名称',
  `teacher_id` bigint NOT NULL,
  `head` bigint NULL,
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_class_teacher` FOREIGN KEY (`teacher_id`) REFERENCES `teacher` (`id`),
  CONSTRAINT `fk_class_head` FOREIGN KEY (`head`) REFERENCES `teacher` (`id`)
) ENGINE = InnoDB COMMENT = '班级表';

-- 复合主键中间表：两列全是主键、全是外键 → 必须判成 m:n 联系
CREATE TABLE `teacher_class` (
  `teacher_id` bigint NOT NULL,
  `class_id` bigint NOT NULL,
  `assign_time` datetime NOT NULL,
  PRIMARY KEY (`teacher_id`, `class_id`)
) ENGINE = InnoDB;

CREATE TABLE `student` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '学生ID',
  `class_id` bigint NOT NULL,
  `name` varchar(50) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '学生表';
