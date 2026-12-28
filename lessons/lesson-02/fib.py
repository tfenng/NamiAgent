def fibonacci(n):
    """返回斐波那契数列前 n 项"""
    fib = [0, 1]
    for i in range(2, n):
        fib.append(fib[-1] + fib[-2])
    return fib[:n]

# 输出前 10 项
result = fibonacci(10)
print(result)
