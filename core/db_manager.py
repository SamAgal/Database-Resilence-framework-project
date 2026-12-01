import pymysql
from config.settings import Config

class DatabaseManager:
    @staticmethod
    def get_connection(use_db=True):
        params = {
            'host': Config.DB_HOST,
            'user': Config.DB_USER,
            'password': Config.DB_PASSWORD,
            'cursorclass': pymysql.cursors.DictCursor,
            'autocommit': False
        }
        if use_db:
            params['database'] = Config.DB_NAME
        return pymysql.connect(**params)

    @classmethod
    def initialize_infrastructure(cls):
        conn = cls.get_connection(use_db=False)
        with conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {Config.DB_NAME};")
        conn.commit()
        conn.close()

        conn = cls.get_connection(use_db=True)
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS buffer_pages (
                    page_id VARCHAR(32) PRIMARY KEY,
                    sector_name VARCHAR(64) NOT NULL,
                    data_value INT NOT NULL,
                    dirty_flag TINYINT(1) DEFAULT 0,
                    last_lsn INT DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS wal_journal (
                    lsn INT AUTO_INCREMENT PRIMARY KEY,
                    tx_id VARCHAR(40) NOT NULL,
                    op_type VARCHAR(24) NOT NULL,
                    page_id VARCHAR(32),
                    before_img INT,
                    after_img INT,
                    tx_state VARCHAR(20) DEFAULT 'ACTIVE',
                    checksum VARCHAR(64),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS checkpoint_registry (
                    ckpt_id INT AUTO_INCREMENT PRIMARY KEY,
                    lsn_marker INT NOT NULL,
                    active_tx_count INT NOT NULL,
                    dirty_page_count INT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("SELECT COUNT(*) AS cnt FROM buffer_pages;")
            if cursor.fetchone()['cnt'] == 0:
                cursor.execute("""
                    INSERT INTO buffer_pages (page_id, sector_name, data_value, dirty_flag, last_lsn) VALUES
                    ('PAGE_0x01', 'SECTOR_01', 1024, 0, 0),
                    ('PAGE_0x02', 'SECTOR_02', 2048, 0, 0),
                    ('PAGE_0x03', 'SECTOR_03', 4096, 0, 0),
                    ('PAGE_0x04', 'SECTOR_04', 8192, 0, 0),
                    ('PAGE_0x05', 'SECTOR_05', 16384, 0, 0);
                """)
        conn.commit()
        conn.close()