
CREATE DATABASE IF NOT EXISTS aegissql_demo;
USE aegissql_demo;
CREATE TABLE IF NOT EXISTS staff (
  id INTEGER PRIMARY KEY, name VARCHAR(64), department VARCHAR(64), salary INTEGER
);
INSERT INTO staff VALUES (1,'Alice','Engineering',100),(2,'Bob','Sales',80),(3,'Chen','Engineering',120)
ON DUPLICATE KEY UPDATE name=VALUES(name), department=VALUES(department), salary=VALUES(salary);
