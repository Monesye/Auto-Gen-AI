-- ==============================================================================
-- Hospital triage demo database
-- Native hospital triage schema for departments, doctors, schedules, and appointments.
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS appointments CASCADE;
DROP TABLE IF EXISTS doctor_schedules CASCADE;
DROP TABLE IF EXISTS doctors CASCADE;
DROP TABLE IF EXISTS departments CASCADE;
DROP TABLE IF EXISTS patients CASCADE;

DROP TABLE IF EXISTS customers CASCADE;
DROP TABLE IF EXISTS chat_sessions CASCADE;
DROP TABLE IF EXISTS llm_semantic_cache CASCADE;

-- ------------------------------------------------------------------------------
-- Framework compatibility tables
-- ------------------------------------------------------------------------------

CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    phone VARCHAR(50),
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE chat_sessions (
    session_id VARCHAR(100) PRIMARY KEY,
    context_data JSONB,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE llm_semantic_cache (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(100) NOT NULL,
    prompt_vector vector(1024),
    llm_response TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX llm_semantic_cache_prompt_vector_hnsw
ON llm_semantic_cache USING hnsw (prompt_vector vector_cosine_ops);

-- ------------------------------------------------------------------------------
-- Hospital-native business tables
-- ------------------------------------------------------------------------------

CREATE TABLE patients (
    patient_id SERIAL PRIMARY KEY,
    customer_id INTEGER UNIQUE REFERENCES customers(customer_id) ON DELETE CASCADE,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) UNIQUE,
    password VARCHAR(255),
    id_card VARCHAR(30),
    gender VARCHAR(20),
    age INTEGER,
    birth_date DATE,
    phone VARCHAR(50),
    allergy_history TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE departments (
    department_id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(150) NOT NULL,
    description TEXT NOT NULL,
    responsibilities TEXT NOT NULL,
    floor VARCHAR(50) NOT NULL,
    room VARCHAR(50) NOT NULL,
    emergency_keywords TEXT,
    embedding vector(1024)
);

CREATE TABLE doctors (
    doctor_id SERIAL PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments(department_id) ON DELETE CASCADE,
    name VARCHAR(150) NOT NULL,
    title VARCHAR(100) NOT NULL,
    specialty TEXT NOT NULL,
    profile TEXT,
    is_available BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE doctor_schedules (
    schedule_id SERIAL PRIMARY KEY,
    doctor_id INTEGER NOT NULL REFERENCES doctors(doctor_id) ON DELETE CASCADE,
    schedule_date DATE NOT NULL,
    time_slot VARCHAR(50) NOT NULL,
    total_slots INTEGER NOT NULL DEFAULT 20,
    available_slots INTEGER NOT NULL DEFAULT 20,
    UNIQUE (doctor_id, schedule_date, time_slot)
);

CREATE TABLE appointments (
    appointment_id SERIAL PRIMARY KEY,
    appointment_number VARCHAR(100) UNIQUE NOT NULL,
    patient_id INTEGER NOT NULL REFERENCES patients(patient_id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(doctor_id),
    schedule_id INTEGER NOT NULL REFERENCES doctor_schedules(schedule_id),
    reason TEXT,
    status VARCHAR(50) NOT NULL DEFAULT 'Booked',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    cancelled_at TIMESTAMP
);

-- ------------------------------------------------------------------------------
-- Seed data
-- ------------------------------------------------------------------------------

INSERT INTO customers (name, email, password, phone) VALUES
('Alice Johnson', 'alice@example.com', '123456', '13800138001'),
('Bob Smith', 'bob@example.com', '123456', '13800138002'),
('Cathy Lee', 'cathy@example.com', '123456', '13800138003'),
('David Chen', 'david@example.com', '123456', '13800138004'),
('Eva Green', 'eva@example.com', '123456', '13800138005'),
('Frank Wright', 'frank@example.com', '123456', '13800138006'),
('Grace Hall', 'grace@example.com', '123456', '13800138007'),
('Henry Ford', 'henry@example.com', '123456', '13800138008'),
('Ivy Adams', 'ivy@example.com', '123456', '13800138009'),
('Jack White', 'jack@example.com', '123456', '13800138010');

INSERT INTO patients (customer_id, name, email, password, id_card, gender, age, birth_date, phone, allergy_history) VALUES
(1, 'Alice Johnson', 'alice@example.com', '123456', '110101199001010011', 'Female', 36, '1990-01-01', '13800138001', 'None known'),
(2, 'Bob Smith', 'bob@example.com', '123456', '110101198805050022', 'Male', 38, '1988-05-05', '13800138002', 'Penicillin allergy'),
(3, 'Cathy Lee', 'cathy@example.com', '123456', '110101199203030033', 'Female', 34, '1992-03-03', '13800138003', 'None known'),
(4, 'David Chen', 'david@example.com', '123456', '110101197912120044', 'Male', 47, '1979-12-12', '13800138004', 'Cephalosporin allergy'),
(5, 'Eva Green', 'eva@example.com', '123456', '110101199507070055', 'Female', 31, '1995-07-07', '13800138005', 'None known'),
(6, 'Frank Wright', 'frank@example.com', '123456', '110101198306060066', 'Male', 43, '1983-06-06', '13800138006', 'None known'),
(7, 'Grace Hall', 'grace@example.com', '123456', '110101199911110077', 'Female', 27, '1999-11-11', '13800138007', 'None known'),
(8, 'Henry Ford', 'henry@example.com', '123456', '110101197501010088', 'Male', 51, '1975-01-01', '13800138008', 'None known'),
(9, 'Ivy Adams', 'ivy@example.com', '123456', '110101200002020099', 'Female', 26, '2000-02-02', '13800138009', 'None known'),
(10, 'Jack White', 'jack@example.com', '123456', '110101198001010010', 'Male', 46, '1980-01-01', '13800138010', 'None known');

INSERT INTO departments (code, name, description, responsibilities, floor, room, emergency_keywords) VALUES
('DEP-NEURO', '神经内科', '处理头痛、头晕、肢体麻木、睡眠障碍等神经系统问题。', '头痛, 头晕, 手脚麻木, 失眠, 记忆力下降', '3楼', '302诊室', '突然口角歪斜, 肢体无力, 意识障碍'),
('DEP-RESP', '呼吸内科', '处理咳嗽、咳痰、发热、胸闷、气喘等呼吸系统问题。', '咳嗽, 咳痰, 发热, 胸闷, 气喘, 咽痛', '2楼', '205诊室', '呼吸困难, 紫绀, 胸痛明显'),
('DEP-GASTRO', '消化内科', '处理腹痛、腹泻、恶心、呕吐、反酸、胃痛等消化系统问题。', '腹痛, 腹泻, 恶心, 呕吐, 胃痛, 反酸', '4楼', '401诊室', '剧烈腹痛, 呕血, 黑便'),
('DEP-CARDIO', '心血管内科', '处理胸闷、心悸、高血压、心前区不适等心血管问题。', '胸闷, 心悸, 胸痛, 高血压, 气短', '3楼', '315诊室', '持续胸痛, 大汗, 濒死感'),
('DEP-ORTHO', '骨科', '处理关节疼痛、骨折、扭伤、颈肩腰腿痛等骨骼肌肉问题。', '关节痛, 腰痛, 扭伤, 骨折, 颈肩痛', '5楼', '508诊室', '开放性骨折, 严重外伤'),
('DEP-DERM', '皮肤科', '处理皮疹、瘙痒、过敏、痤疮、皮肤感染等问题。', '皮疹, 瘙痒, 过敏, 红斑, 痤疮', '2楼', '218诊室', '大面积过敏伴呼吸困难'),
('DEP-ENT', '耳鼻喉科', '处理咽痛、鼻塞、耳痛、听力下降、鼻出血等问题。', '咽痛, 鼻塞, 耳痛, 耳鸣, 鼻出血', '2楼', '226诊室', '严重喉头水肿, 呼吸困难'),
('DEP-OPH', '眼科', '处理眼红、眼痛、视物模糊、流泪、异物感等问题。', '眼红, 眼痛, 视物模糊, 流泪, 异物感', '2楼', '230诊室', '突发视力下降, 眼外伤'),
('DEP-URO', '泌尿外科', '处理尿痛、尿频、血尿、腰痛、泌尿结石等问题。', '尿频, 尿急, 尿痛, 血尿, 腰痛', '4楼', '418诊室', '尿潴留, 高热寒战伴腰痛'),
('DEP-GYN', '妇科', '处理月经异常、下腹痛、白带异常、妇科炎症等问题。', '月经异常, 下腹痛, 白带异常, 痛经', '6楼', '601诊室', '孕期出血, 剧烈腹痛'),
('DEP-PEDS', '儿科', '处理儿童发热、咳嗽、腹泻、皮疹、生长发育咨询等问题。', '儿童发热, 咳嗽, 腹泻, 皮疹, 哭闹', '1楼', '108诊室', '儿童高热惊厥, 精神差, 呼吸困难'),
('DEP-EMERG', '急诊科', '处理胸痛、呼吸困难、意识障碍、严重外伤等急危重症。', '胸痛, 呼吸困难, 昏迷, 大出血, 严重外伤', '1楼', '急诊大厅', '急危重症直接到急诊或拨打急救电话');

INSERT INTO doctors (department_id, name, title, specialty, profile) VALUES
(1, '王主任', '主任医师', '头痛头晕、脑血管病、睡眠障碍', '神经内科专家'),
(1, '李医生', '主治医师', '周围神经病、眩晕、失眠', '神经内科常见病诊疗'),
(2, '张主任', '主任医师', '慢性咳嗽、哮喘、肺部感染', '呼吸内科专家'),
(2, '赵医生', '主治医师', '发热咳嗽、支气管炎、咽痛', '呼吸内科常见病诊疗'),
(3, '陈主任', '主任医师', '胃痛、反酸、炎症性肠病', '消化内科专家'),
(3, '刘医生', '主治医师', '腹泻、腹痛、消化不良', '消化内科常见病诊疗'),
(4, '孙主任', '主任医师', '胸痛、冠心病、高血压', '心血管内科专家'),
(4, '周医生', '主治医师', '心悸、高血压、心律失常', '心血管内科常见病诊疗'),
(5, '吴主任', '主任医师', '骨折、关节疾病、腰腿痛', '骨科专家'),
(5, '郑医生', '主治医师', '扭伤、颈肩腰腿痛、运动损伤', '骨科常见病诊疗'),
(6, '冯主任', '主任医师', '过敏性皮炎、湿疹、银屑病', '皮肤科专家'),
(6, '蒋医生', '主治医师', '皮疹、瘙痒、痤疮', '皮肤科常见病诊疗'),
(7, '韩主任', '主任医师', '鼻炎、咽喉炎、听力下降', '耳鼻喉科专家'),
(7, '曹医生', '主治医师', '咽痛、鼻塞、耳痛', '耳鼻喉科常见病诊疗'),
(8, '朱主任', '主任医师', '白内障、青光眼、眼底病', '眼科专家'),
(8, '秦医生', '主治医师', '结膜炎、干眼、视疲劳', '眼科常见病诊疗'),
(9, '何主任', '主任医师', '泌尿结石、前列腺疾病、血尿', '泌尿外科专家'),
(9, '马医生', '主治医师', '尿频尿急尿痛、泌尿感染', '泌尿外科常见病诊疗'),
(10, '林主任', '主任医师', '月经异常、妇科炎症、盆腔疼痛', '妇科专家'),
(10, '高医生', '主治医师', '白带异常、痛经、妇科常见病', '妇科常见病诊疗'),
(11, '罗主任', '主任医师', '儿童发热、呼吸系统疾病、消化问题', '儿科专家'),
(11, '许医生', '主治医师', '儿童咳嗽、腹泻、皮疹', '儿科常见病诊疗'),
(12, '急诊值班医生', '急诊医师', '急危重症初步处置', '急诊值班医生'),
(12, '创伤值班医生', '急诊医师', '外伤、出血、骨折急诊处理', '创伤急诊医生');

INSERT INTO doctor_schedules (doctor_id, schedule_date, time_slot, total_slots, available_slots)
SELECT doctor_id, CURRENT_DATE + day_offset, slot_name, 20, 12
FROM doctors
CROSS JOIN generate_series(0, 6) AS day_offset
CROSS JOIN (VALUES ('上午'), ('下午')) AS slots(slot_name);

INSERT INTO appointments (appointment_number, patient_id, doctor_id, schedule_id, reason, status)
SELECT 'APT-HOSP-001', 1, 3, schedule_id, '咳嗽三天，伴咽痛', 'Booked'
FROM doctor_schedules
WHERE doctor_id = 3
ORDER BY schedule_date, time_slot
LIMIT 1;

INSERT INTO appointments (appointment_number, patient_id, doctor_id, schedule_id, reason, status)
SELECT 'APT-HOSP-002', 2, 1, schedule_id, '反复头痛头晕', 'Booked'
FROM doctor_schedules
WHERE doctor_id = 1
ORDER BY schedule_date, time_slot
LIMIT 1;

UPDATE doctor_schedules
SET available_slots = available_slots - 1
WHERE schedule_id IN (SELECT schedule_id FROM appointments);
