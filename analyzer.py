import numpy as np

def detect_memory_leak(ram_private_data):
    """
    偵測記憶體洩漏趨勢。
    
    Args:
        ram_private_data (list of float): 近期的 Private Bytes (MB) 數據序列，按照時間排序（舊到新）。
        
    Returns:
        dict: 包含診斷結果的字典。
              - has_leak (bool): 是否偵測到洩漏
              - slope (float): 增長斜率 (MB/次)
              - warning_level (str): 'None', 'Low', 'High'
              - message (str): 人性化建議訊息
    """
    if not ram_private_data or len(ram_private_data) < 10:
        return {
            "has_leak": False,
            "slope": 0.0,
            "warning_level": "None",
            "message": "數據量不足，需要更多時間收集數據以進行分析。"
        }
        
    # 建立 X 軸數據 (時間序列的索引 0, 1, 2...)
    x = np.arange(len(ram_private_data))
    y = np.array(ram_private_data)
    
    # 使用 numpy.polyfit 進行一階線性回歸，取得斜率 (m) 和截距 (c)
    # y = m*x + c
    m, c = np.polyfit(x, y, 1)
    
    # 判斷洩漏的邏輯 (這是一個 MVP 的簡化邏輯，可依需求調整閾值)
    # 假設採樣頻率為每秒 1 次：
    # slope = 0.1 MB/s 意味著每秒增長 0.1 MB，一分鐘增長 6 MB。
    
    threshold_low = 0.05  # MB/次 (例如：每次採樣增長超過 50KB)
    threshold_high = 0.5   # MB/次 (例如：每次採樣增長超過 500KB)
    
    if m >= threshold_high:
        return {
            "has_leak": True,
            "slope": m,
            "warning_level": "High",
            "message": f"【嚴重警告】偵測到記憶體呈顯著上升趨勢 (斜率: {m:.2f} MB/次)。這可能是一個嚴重的記憶體洩漏 (Memory Leak)，建議立即檢查是否有不斷建立且未釋放的大型物件（例如全域陣列、未關閉的連線或事件監聽器）。"
        }
    elif m >= threshold_low:
        return {
            "has_leak": True,
            "slope": m,
            "warning_level": "Low",
            "message": f"【注意】記憶體有緩慢增長趨勢 (斜率: {m:.2f} MB/次)。如果這是一個長時間執行的程式，請觀察是否與特定操作（如開啟新視窗或加載資源）有關，並確認資源是否有被正確釋放（例如檢查單例模式）。"
        }
    else:
        return {
            "has_leak": False,
            "slope": m,
            "warning_level": "None",
            "message": "目前記憶體佔用穩定，未偵測到明顯的洩漏趨勢。"
        }

def calculate_load_score(cpu_usage, ram_usage_percent):
    """
    計算系統負載評分。
    
    Args:
        cpu_usage (float): 系統總體 CPU 使用率 (0-100)
        ram_usage_percent (float): 系統總體記憶體使用率 (0-100)
        
    Returns:
        tuple: (評分 0-100, 壓力等級字串)
    """
    # 簡單的加權計算：CPU 佔 60%，RAM 佔 40%
    score = (cpu_usage * 0.6) + (ram_usage_percent * 0.4)
    
    if score >= 90:
        level = "極高 (Critically High)"
    elif score >= 75:
        level = "高 (High)"
    elif score >= 50:
        level = "中等 (Moderate)"
    else:
        level = "低 (Low/Normal)"
        
    return score, level

# 簡單測試
if __name__ == "__main__":
    print("--- 測試分析引擎 ---")
    
    # 模擬穩定的記憶體數據
    stable_data = [100.0, 100.5, 99.8, 101.0, 100.2] * 4
    print("穩定數據測試:")
    print(detect_memory_leak(stable_data))
    
    # 模擬發生洩漏的數據
    leak_data = [100.0 + i*0.2 for i in range(20)]
    print("\n洩漏數據測試:")
    print(detect_memory_leak(leak_data))
