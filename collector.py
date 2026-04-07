import time
import psutil
from datetime import datetime
import threading

# 嘗試載入 gputil，若系統沒有 NVIDIA GPU 驅動可能會失敗
try:
    import GPUtil
    GPU_AVAILABLE = True
except ImportError:
    GPU_AVAILABLE = False
except Exception:
    GPU_AVAILABLE = False

from database import get_db_session, ResourceLog, ProcessInfo

class MonitorCollector:
    def __init__(self, pid, interval=1.0):
        self.pid = pid
        self.interval = interval
        self.is_monitoring = False
        self.thread = None
        self._target_process = None
        
        try:
            self._target_process = psutil.Process(self.pid)
        except psutil.NoSuchProcess:
            self._target_process = None

    def get_system_stats(self):
        """獲取全域系統資源狀態"""
        cpu_usage = psutil.cpu_percent(interval=None)
        ram_info = psutil.virtual_memory()
        return {
            "cpu_usage": cpu_usage,
            "ram_usage_percent": ram_info.percent
        }

    def get_process_tree_metrics(self):
        """
        獲取目標進程及其所有子進程的資源加總
        """
        if not self._target_process or not self._target_process.is_running():
            return None

        total_cpu = 0.0
        total_private_bytes = 0.0
        total_working_set = 0.0

        try:
            # 獲取主進程與所有子進程
            procs = [self._target_process] + self._target_process.children(recursive=True)
            
            for p in procs:
                try:
                    # CPU 使用率
                    total_cpu += p.cpu_percent(interval=None)
                    
                    # 記憶體資訊
                    mem_info = p.memory_info()
                    # rss 通常對應 Working Set，vms 通常對應 Private Bytes (在 Windows 上的近似值)
                    # 轉換為 MB
                    total_working_set += mem_info.rss / (1024 * 1024)
                    total_private_bytes += mem_info.vms / (1024 * 1024)
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
                    
        except psutil.NoSuchProcess:
            return None
            
        # 取得 GPU 資訊 (若可用)
        gpu_usage = None
        if GPU_AVAILABLE:
            try:
                gpus = GPUtil.getGPUs()
                if gpus:
                    # 取第一張 GPU 的使用率 (0-100)
                    gpu_usage = gpus[0].load * 100
            except Exception:
                pass

        return {
            "cpu_usage": total_cpu,
            "ram_private": total_private_bytes,
            "ram_working_set": total_working_set,
            "gpu_usage": gpu_usage
        }

    def _collect_loop(self):
        """背景採集迴圈"""
        # 初始化 CPU 採樣 (第一次呼叫 cpu_percent 會返回 0)
        if self._target_process:
            try:
                self._target_process.cpu_percent(interval=None)
            except:
                pass
                
        # 儲存進程資訊到 processes 表
        session = get_db_session()
        try:
            if self._target_process:
                proc_info = session.query(ProcessInfo).filter(ProcessInfo.pid == self.pid).first()
                if not proc_info:
                    proc_info = ProcessInfo(pid=self.pid, name=self._target_process.name())
                    session.add(proc_info)
                    session.commit()
        except Exception as e:
            print(f"寫入進程資訊失敗: {e}")
        finally:
            session.close()

        while self.is_monitoring:
            metrics = self.get_process_tree_metrics()
            
            if metrics:
                # 寫入資料庫
                session = get_db_session()
                try:
                    log_entry = ResourceLog(
                        pid=self.pid,
                        cpu_usage=metrics["cpu_usage"],
                        ram_private=metrics["ram_private"],
                        ram_working_set=metrics["ram_working_set"],
                        gpu_usage=metrics["gpu_usage"],
                        timestamp=datetime.now(timezone.utc)
                    )
                    session.add(log_entry)
                    session.commit()
                except Exception as e:
                    print(f"寫入日誌失敗: {e}")
                finally:
                    session.close()
            else:
                print(f"無法獲取 PID {self.pid} 的指標，進程可能已終止。")
                self.stop()
                break
                
            time.sleep(self.interval)

    def start(self):
        """啟動監控執行緒"""
        if self.is_monitoring:
            return
            
        if not self._target_process or not self._target_process.is_running():
            print(f"錯誤: 找不到 PID {self.pid} 或進程未執行。")
            return
            
        self.is_monitoring = True
        self.thread = threading.Thread(target=self._collect_loop, daemon=True)
        self.thread.start()
        print(f"開始監控 PID: {self.pid}")

    def stop(self):
        """停止監控"""
        self.is_monitoring = False
        if self.thread:
            self.thread.join(timeout=2.0)
        print(f"停止監控 PID: {self.pid}")

# 簡單測試
if __name__ == "__main__":
    import os
    # 監控自己的進程做測試
    my_pid = os.getpid()
    collector = MonitorCollector(my_pid, interval=1.0)
    
    print("系統狀態:", collector.get_system_stats())
    
    collector.start()
    try:
        time.sleep(5)
    except KeyboardInterrupt:
        pass
    finally:
        collector.stop()
        print("測試結束。")
