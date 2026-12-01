import time
from core.db_manager import DatabaseManager
from core.wal_engine import WALEngine

class AerisRecoveryEngine:
    @classmethod
    def execute_recovery(cls):
        start_time = time.time()
        conn = DatabaseManager.get_connection()
        trace = []

        with conn.cursor() as cursor:
            cursor.execute("SELECT MAX(lsn_marker) AS last_ckpt FROM checkpoint_registry")
            ckpt_row = cursor.fetchone()
            last_ckpt = ckpt_row['last_ckpt'] if ckpt_row and ckpt_row['last_ckpt'] else 0

            trace.append(f"[● AERIS] Booting recovery daemon. Last Checkpoint LSN: {last_ckpt}")
            cursor.execute("SELECT * FROM wal_journal ORDER BY lsn ASC")
            logs = cursor.fetchall()

            if not logs:
                conn.close()
                return {'trace': ["[● AERIS] Journal empty. Zero anomalies detected."], 'rto_ms': 0}

            committed_set = set()
            loser_set = set()
            dirty_page_table = {}

            for entry in logs:
                tx = entry['tx_id']
                op = entry['op_type']
                if op == 'BEGIN':
                    loser_set.add(tx)
                elif op == 'UPDATE':
                    if entry['page_id'] not in dirty_page_table:
                        dirty_page_table[entry['page_id']] = entry['lsn']
                elif op == 'COMMIT':
                    committed_set.add(tx)
                    loser_set.discard(tx)

            trace.append(f"[PHASE 1 :: ANALYSIS] Winners: {list(committed_set)} | Losers: {list(loser_set)} | DPT Entries: {len(dirty_page_table)}")

            redo_count = 0
            for entry in logs:
                if entry['op_type'] == 'UPDATE':
                    cursor.execute("""
                        UPDATE buffer_pages 
                        SET data_value = %s, last_lsn = %s, dirty_flag = 0 
                        WHERE page_id = %s
                    """, (entry['after_img'], entry['lsn'], entry['page_id']))
                    redo_count += 1
                    trace.append(f"[PHASE 2 :: REDO] LSN {entry['lsn']} -> Applied {entry['page_id']} = {entry['after_img']}")

            undo_count = 0
            for entry in reversed(logs):
                if entry['op_type'] == 'UPDATE' and entry['tx_id'] in loser_set:
                    clr_lsn = WALEngine.append_log(
                        cursor, entry['tx_id'], 'CLR_UNDO', entry['page_id'],
                        entry['after_img'], entry['before_img'], 'ABORTED'
                    )
                    cursor.execute("""
                        UPDATE buffer_pages 
                        SET data_value = %s, last_lsn = %s, dirty_flag = 0 
                        WHERE page_id = %s
                    """, (entry['before_img'], clr_lsn, entry['page_id']))
                    undo_count += 1
                    trace.append(f"[PHASE 3 :: UNDO] CLR LSN {clr_lsn} -> Reverted {entry['tx_id']} on {entry['page_id']} to {entry['before_img']}")

            if loser_set:
                cursor.execute("UPDATE wal_journal SET tx_state = 'ABORTED' WHERE tx_id IN %s", (tuple(loser_set),))

        conn.commit()
        conn.close()
        rto_ms = round((time.time() - start_time) * 1000, 2)
        trace.append(f"[● AERIS] Recovery finalized in {rto_ms}ms. Redo Ops: {redo_count} | Undo Ops: {undo_count}")
        return {'trace': trace, 'rto_ms': rto_ms, 'redo_count': redo_count, 'undo_count': undo_count}
