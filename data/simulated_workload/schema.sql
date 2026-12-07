

CREATE DATABASE IF NOT EXISTS realistic_finance;
USE realistic_finance;

CREATE TABLE finance_customers (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    id_card_no VARCHAR(18) NOT NULL COMMENT 'National ID - highly sensitive',
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(100),
    address VARCHAR(255),
    risk_level ENUM('LOW', 'MEDIUM', 'HIGH') DEFAULT 'LOW',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_phone (phone),
    INDEX idx_risk (risk_level)
) COMMENT='Customer master data with PII';

CREATE TABLE finance_accounts (
    account_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    account_no VARCHAR(32) NOT NULL UNIQUE,
    account_type ENUM('CHECKING', 'SAVINGS', 'CREDIT') NOT NULL,
    balance DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    credit_limit DECIMAL(18,2) DEFAULT NULL,
    status ENUM('ACTIVE', 'FROZEN', 'CLOSED') DEFAULT 'ACTIVE',
    opened_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_customer (customer_id),
    INDEX idx_account_no (account_no)
) COMMENT='Customer accounts';

CREATE TABLE finance_transactions (
    txn_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    account_id INT NOT NULL,
    txn_type ENUM('DEPOSIT', 'WITHDRAWAL', 'TRANSFER_IN', 'TRANSFER_OUT', 'PAYMENT') NOT NULL,
    amount DECIMAL(18,2) NOT NULL,
    counterparty_account VARCHAR(32),
    description VARCHAR(255),
    txn_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status ENUM('PENDING', 'COMPLETED', 'FAILED', 'REVERSED') DEFAULT 'PENDING',
    INDEX idx_account (account_id),
    INDEX idx_txn_time (txn_time),
    INDEX idx_status (status)
) COMMENT='Transaction ledger';

CREATE TABLE finance_cards (
    card_id INT AUTO_INCREMENT PRIMARY KEY,
    account_id INT NOT NULL,
    card_no VARCHAR(19) NOT NULL UNIQUE COMMENT 'Masked in most queries',
    card_type ENUM('DEBIT', 'CREDIT', 'PREPAID') NOT NULL,
    expiry_date DATE NOT NULL,
    cvv_hash VARCHAR(64) NOT NULL COMMENT 'Never stored plaintext',
    status ENUM('ACTIVE', 'BLOCKED', 'EXPIRED') DEFAULT 'ACTIVE',
    issued_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_account (account_id)
) COMMENT='Payment cards';



CREATE DATABASE IF NOT EXISTS realistic_ecommerce;
USE realistic_ecommerce;

CREATE TABLE ecom_users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL,
    phone VARCHAR(20),
    real_name VARCHAR(50) COMMENT 'Optional, sensitive',
    user_type ENUM('BUYER', 'SELLER', 'ADMIN') DEFAULT 'BUYER',
    status ENUM('ACTIVE', 'SUSPENDED', 'DELETED') DEFAULT 'ACTIVE',
    registered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_login DATETIME,
    INDEX idx_username (username),
    INDEX idx_email (email)
) COMMENT='Platform users';

CREATE TABLE ecom_products (
    product_id INT AUTO_INCREMENT PRIMARY KEY,
    seller_id INT NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    category VARCHAR(50),
    price DECIMAL(10,2) NOT NULL,
    stock_qty INT NOT NULL DEFAULT 0,
    status ENUM('LISTED', 'SOLD_OUT', 'REMOVED') DEFAULT 'LISTED',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_seller (seller_id),
    INDEX idx_category (category),
    INDEX idx_status (status)
) COMMENT='Product catalog';

CREATE TABLE ecom_orders (
    order_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    buyer_id INT NOT NULL,
    total_amount DECIMAL(12,2) NOT NULL,
    status ENUM('CREATED', 'PAID', 'SHIPPED', 'DELIVERED', 'CANCELLED', 'REFUNDED') DEFAULT 'CREATED',
    shipping_address VARCHAR(255),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    paid_at DATETIME,
    shipped_at DATETIME,
    delivered_at DATETIME,
    INDEX idx_buyer (buyer_id),
    INDEX idx_status (status),
    INDEX idx_created (created_at)
) COMMENT='Order master';

CREATE TABLE ecom_order_items (
    item_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    subtotal DECIMAL(12,2) NOT NULL,
    INDEX idx_order (order_id),
    INDEX idx_product (product_id)
) COMMENT='Order line items';

CREATE TABLE ecom_payments (
    payment_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    payment_method ENUM('ALIPAY', 'WECHAT', 'CARD', 'BANK_TRANSFER') NOT NULL,
    amount DECIMAL(12,2) NOT NULL,
    status ENUM('PENDING', 'SUCCESS', 'FAILED', 'REFUNDED') DEFAULT 'PENDING',
    transaction_no VARCHAR(64),
    paid_at DATETIME,
    INDEX idx_order (order_id),
    INDEX idx_txn_no (transaction_no)
) COMMENT='Payment records';



CREATE DATABASE IF NOT EXISTS realistic_enterprise;
USE realistic_enterprise;

CREATE TABLE ent_departments (
    dept_id INT AUTO_INCREMENT PRIMARY KEY,
    dept_name VARCHAR(100) NOT NULL,
    parent_dept_id INT DEFAULT NULL COMMENT 'Self-reference for hierarchy',
    manager_id INT DEFAULT NULL,
    budget DECIMAL(15,2) COMMENT 'Sensitive financial data',
    location VARCHAR(50),
    INDEX idx_parent (parent_dept_id),
    INDEX idx_manager (manager_id)
) COMMENT='Department hierarchy';

CREATE TABLE ent_employees (
    emp_id INT AUTO_INCREMENT PRIMARY KEY,
    dept_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    position VARCHAR(50),
    hire_date DATE NOT NULL,
    salary DECIMAL(12,2) COMMENT 'Highly sensitive',
    bonus DECIMAL(10,2) COMMENT 'Sensitive',
    performance_score DECIMAL(3,2) COMMENT 'HR only',
    status ENUM('ACTIVE', 'ON_LEAVE', 'TERMINATED') DEFAULT 'ACTIVE',
    INDEX idx_dept (dept_id),
    INDEX idx_email (email),
    INDEX idx_status (status)
) COMMENT='Employee master';

CREATE TABLE ent_projects (
    project_id INT AUTO_INCREMENT PRIMARY KEY,
    project_name VARCHAR(100) NOT NULL,
    dept_id INT NOT NULL,
    lead_emp_id INT,
    start_date DATE,
    end_date DATE,
    budget DECIMAL(15,2) COMMENT 'Sensitive',
    status ENUM('PLANNING', 'ACTIVE', 'COMPLETED', 'CANCELLED') DEFAULT 'PLANNING',
    INDEX idx_dept (dept_id),
    INDEX idx_lead (lead_emp_id)
) COMMENT='Project registry';

CREATE TABLE ent_project_assignments (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    project_id INT NOT NULL,
    emp_id INT NOT NULL,
    role ENUM('LEAD', 'MEMBER', 'CONSULTANT') DEFAULT 'MEMBER',
    assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    hours_allocated INT DEFAULT 0,
    INDEX idx_project (project_id),
    INDEX idx_emp (emp_id)
) COMMENT='Project team assignments';

CREATE TABLE ent_salary_history (
    record_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    emp_id INT NOT NULL,
    effective_date DATE NOT NULL,
    base_salary DECIMAL(12,2) NOT NULL,
    bonus DECIMAL(10,2),
    adjustment_reason VARCHAR(100),
    approved_by INT COMMENT 'Manager who approved',
    INDEX idx_emp (emp_id),
    INDEX idx_effective (effective_date)
) COMMENT='Salary change audit log - highly restricted';

