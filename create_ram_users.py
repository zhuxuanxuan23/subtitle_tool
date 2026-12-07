# -*- coding: utf-8 -*-
"""
批量创建阿里云 RAM 子账号（每个买家一个），
只授权 DashScope 大模型权限（ASR 识别用），并生成 AccessKey。

用法:
  python3 create_ram_users.py --count 10
  输出: ram_accounts.csv（用户名, AccessKeyId, AccessKeySecret）

依赖: aliyun CLI 已配置（~/.aliyun/config.json）
"""
import argparse
import csv
import os
import subprocess
import sys

POLICY = "AliyunDashscopeFullAccess"
POLICY_TYPE = "System"


def run(cmd, timeout=60):
    """调用 aliyun CLI，返回解析后的 JSON dict；失败抛异常。"""
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"命令超时: {' '.join(cmd)}")
    if out.returncode != 0:
        raise RuntimeError(f"命令失败 [{out.returncode}]: {' '.join(cmd)}\n{out.stderr[:500]}")
    import json
    return json.loads(out.stdout) if out.stdout.strip() else {}


def user_exists(name):
    try:
        run(["aliyun", "ram", "GetUser", "--UserName", name])
        return True
    except RuntimeError:
        return False


def create_user(name):
    """创建用户；已存在则跳过。返回 (created, message)"""
    if user_exists(name):
        return False, "已存在"
    run(["aliyun", "ram", "CreateUser", "--UserName", name, "--DisplayName", name])
    return True, "已创建"


def create_access_key(name):
    """生成 AccessKey，返回 (AccessKeyId, AccessKeySecret)"""
    d = run(["aliyun", "ram", "CreateAccessKey", "--UserName", name])
    ak = d.get("AccessKey", {})
    return ak.get("AccessKeyId", ""), ak.get("AccessKeySecret", "")


def attach_policy(name):
    """绑定 DashScope 权限策略。"""
    run([
        "aliyun", "ram", "AttachPolicyToUser",
        "--UserName", name,
        "--PolicyName", POLICY,
        "--PolicyType", POLICY_TYPE,
    ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=10, help="创建数量")
    ap.add_argument("--prefix", default="buyer", help="用户名前缀")
    ap.add_argument("--out", default="ram_accounts.csv", help="输出清单")
    args = ap.parse_args()

    if not os.path.exists(os.path.expanduser("~/.aliyun/config.json")):
        print("❌ 未找到 aliyun CLI 配置，请先配置凭证")
        sys.exit(1)

    results = []
    base = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(base, args.out)

    print(f"开始批量创建 {args.count} 个子账号（策略: {POLICY}）...\n")

    for i in range(1, args.count + 1):
        name = f"{args.prefix}{i:02d}"
        try:
            created, msg = create_user(name)
            if not created:
                print(f"  [{name}] 用户已存在，跳过创建（不重复发 key）")
                continue

            ak_id, ak_secret = create_access_key(name)
            attach_policy(name)
            results.append((name, ak_id, ak_secret))
            print(f"  ✅ [{name}] 创建+授权+生成key 完成")
        except Exception as e:
            print(f"  ❌ [{name}] 失败: {e}")

    # 写 CSV
    with open(out_path, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["用户名", "AccessKeyId", "AccessKeySecret"])
        for row in results:
            w.writerow(row)

    print(f"\n📄 清单已写入: {out_path}（{len(results)} 个账号）")
    print("⚠️  此文件含密钥，务必妥善保管！用完可删除。")
    if not results:
        print("❌ 本次没有新建任何账号（可能全部已存在），未生成 key")


if __name__ == "__main__":
    main()
