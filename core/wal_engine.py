import hashlib
import time
from core.db_manager import DatabaseManager

class WALEngine:
    @staticmethod
    def _compute_checksum(tx_id, op_type, page_id, after_img):
        raw = f"{tx_id}:{op_type}:{page_id}:{after_img}:{time.time()}".encode()
        return hashlib.sha256(raw).hexdigest()[:16]

    @classmethod
    def append_log(cls, cursor, tx_id, op_type, page_id=None, before_img=None, after_img=None, state='ACTIVE'):
        checksum = cls._compute_checksum(tx_id, op_type, page_id, after_img)
        cursor.execute("""
            INSERT INTO wal_journal (tx_id, op_type, page_id, before_img, after_img, tx_state, checksum)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (tx_id, op_type, page_id, before_img, after_img, state, checksum))
        return cursor.lastrowid

    @classmethod
    def begin_transaction(cls, tx_id):
        conn = DatabaseManager.get_connection()
        with conn.cursor() as cursor:
            lsn = cls.append_log(cursor, tx_id, 'BEGIN', state='ACTIVE')
        conn.commit()
        conn.close()
        return lsn

    @classmethod
    def execute_write(cls, tx_id, page_id, new_val):
        conn = DatabaseManager.get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT data_value FROM buffer_pages WHERE page_id = %s", (page_id,))
            row = cursor.fetchone()
            old_val = row['data_value'] if row else 0

            lsn = cls.append_log(cursor, tx_id, 'UPDATE', page_id, old_val, new_val, 'ACTIVE')
            cursor.execute("""
                UPDATE buffer_pages 
                SET data_value = %s, dirty_flag = 1, last_lsn = %s 
                WHERE page_id = %s
            """, (new_val, lsn, page_id))
        conn.commit()
        conn.close()
        return {'lsn': lsn, 'old_val': old_val, 'new_val': new_val}

    @classmethod
    def commit_transaction(cls, tx_id):
        conn = DatabaseManager.get_connection()
        with conn.cursor() as cursor:
            lsn = cls.append_log(cursor, tx_id, 'COMMIT', state='COMMITTED')
            cursor.execute("UPDATE wal_journal SET tx_state = 'COMMITTED' WHERE tx_id = %s", (tx_id,))
        conn.commit()
        conn.close()
        return lsn

    @classmethod
    def fuzzy_checkpoint(cls):
        conn = DatabaseManager.get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(DISTINCT tx_id) AS active_cnt FROM wal_journal WHERE tx_state = 'ACTIVE'")
            active_cnt = cursor.fetchone()['active_cnt']

            cursor.execute("SELECT COUNT(*) AS dirty_cnt FROM buffer_pages WHERE dirty_flag = 1")
            dirty_cnt = cursor.fetchone()['dirty_cnt']

            lsn = cls.append_log(cursor, 'SYS_CKPT', 'CHECKPOINT', state='COMMITTED')
            cursor.execute("UPDATE buffer_pages SET dirty_flag = 0")
            cursor.execute("FLUSH TABLES;")
            cursor.execute("""
                INSERT INTO checkpoint_registry (lsn_marker, active_tx_count, dirty_page_count)
                VALUES (%s, %s, %s)
            """, (lsn, active_cnt, dirty_cnt))
        conn.commit()
        conn.close()
        return {'lsn': lsn, 'active_txs': active_cnt, 'flushed_pages': dirty_cnt}
