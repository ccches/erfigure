-- 示例 schema（虚构）：在线课程学习平台
--
-- 刻意按「最常见的写法」给出，好让示例同时覆盖导入器要处理的几种情况：
--   1. 反引号 + 中文 COMMENT（中文名直接从注释取，不用手填）
--   2. 显式 FOREIGN KEY ... REFERENCES 约束（不是靠命名约定猜的）
--   3. 一个复合主键的中间表 enrollment → 必须被识别成 m:n 联系
--
-- 一共 6 张表 → 5 个实体 + 1 个 m:n 联系。

CREATE TABLE `teacher` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '教师ID',
  `name` varchar(50) NOT NULL COMMENT '姓名',
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '教师';

CREATE TABLE `category` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '分类ID',
  `name` varchar(50) NOT NULL COMMENT '分类名称',
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '课程分类';

CREATE TABLE `course` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '课程ID',
  `title` varchar(100) NOT NULL COMMENT '课程名称',
  `teacher_id` bigint NOT NULL COMMENT '授课教师',
  `category_id` bigint NOT NULL COMMENT '所属分类',
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_course_teacher` FOREIGN KEY (`teacher_id`) REFERENCES `teacher` (`id`),
  CONSTRAINT `fk_course_category` FOREIGN KEY (`category_id`) REFERENCES `category` (`id`)
) ENGINE = InnoDB COMMENT = '课程';

CREATE TABLE `lesson` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '课时ID',
  `course_id` bigint NOT NULL COMMENT '所属课程',
  `title` varchar(100) NOT NULL COMMENT '课时标题',
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_lesson_course` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`)
) ENGINE = InnoDB COMMENT = '课时';

CREATE TABLE `student` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '学生ID',
  `name` varchar(50) NOT NULL COMMENT '姓名',
  PRIMARY KEY (`id`)
) ENGINE = InnoDB COMMENT = '学生';

-- 选课中间表：两列都是主键、都是外键 → 学生 ─选修─ 课程（m:n）
CREATE TABLE `enrollment` (
  `student_id` bigint NOT NULL COMMENT '学生',
  `course_id` bigint NOT NULL COMMENT '课程',
  `enroll_time` datetime NOT NULL COMMENT '选课时间',
  PRIMARY KEY (`student_id`, `course_id`),
  CONSTRAINT `fk_enroll_student` FOREIGN KEY (`student_id`) REFERENCES `student` (`id`),
  CONSTRAINT `fk_enroll_course` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`)
) ENGINE = InnoDB;
