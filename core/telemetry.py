import psutil
from core.db_manager import DatabaseManager

class TelemetryCollector:
    @staticmethod
    def capture_metrics():
        cpu_pct = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        
        conn = DatabaseManager.get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS total_logs FROM wal_journal")
            total_logs = cursor.fetchone()['total_logs']

            cursor.execute("SELECT COUNT(*) AS active_tx FROM wal_journal WHERE op_type='BEGIN' AND tx_state='ACTIVE'")
            active_tx = cursor.fetchone()['active_tx']

            cursor.execute("SELECT COUNT(*) AS dirty_pages FROM buffer_pages WHERE dirty_flag=1")
            dirty_pages = cursor.fetchone()['dirty_pages']

            cursor.execute("SELECT COUNT(*) AS total_pages FROM buffer_pages")
            total_pages = cursor.fetchone()['total_pages']

            cursor.execute("SELECT COUNT(*) AS ckpt_count FROM checkpoint_registry")
            ckpt_count = cursor.fetchone()['ckpt_count']

            cursor.execute("SHOW GLOBAL STATUS LIKE 'Innodb_buffer_pool_reads'")
            innodb_reads = cursor.fetchone()
            
            cursor.execute("SHOW GLOBAL STATUS LIKE 'Innodb_os_log_written'")
            innodb_wal_bytes = cursor.fetchone()

        conn.close()

        return {
            'cpu_percent': cpu_pct,
            'ram_percent': mem.percent,
            'ram_used_gb': round(mem.used / (1024 ** 3), 2),
            'total_logs': total_logs,
            'active_tx': active_tx,
            'dirty_pages': dirty_pages,
            'total_pages': total_pages,
            'ckpt_count': ckpt_count,
            'innodb_reads': innodb_reads['Value'] if innodb_reads else '0',
            'innodb_wal_bytes': innodb_wal_bytes['Value'] if innodb_wal_bytes else '0'
        }
