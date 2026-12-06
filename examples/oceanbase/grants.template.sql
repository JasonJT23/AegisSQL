
CREATE USER 'aegis_reader'@'%' IDENTIFIED BY '__READER_PASSWORD__';
CREATE USER 'aegis_hr'@'%' IDENTIFIED BY '__HR_PASSWORD__';
GRANT SELECT (id, name, department) ON aegissql_demo.staff TO 'aegis_reader'@'%';
GRANT SELECT ON aegissql_demo.staff TO 'aegis_hr'@'%';
