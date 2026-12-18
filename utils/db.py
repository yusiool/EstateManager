# utils/db.py — 数据库工具函数
import math
import pyodbc
from config import DB_CONN_STR


def get_conn():
    """返回 PyODBC 数据库连接"""
    return pyodbc.connect(DB_CONN_STR)


def calc_mean_std(data_list):
    """对数值列表计算 (均值, 标准差)；列表为空则返回 (0, 0)"""
    if not data_list:
        return 0, 0
    n = len(data_list)
    mean = sum(data_list) / n
    variance = sum((x - mean) ** 2 for x in data_list) / n
    std = math.sqrt(variance)
    return mean, std
