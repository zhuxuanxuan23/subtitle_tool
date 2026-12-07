# -*- coding: utf-8 -*-
"""
卖家侧：批量生成授权码。
用法:
  python make_license.py --minutes 30 --count 10
  python make_license.py --minutes 60 --count 1 --tag 客户A
"""
import argparse

import license


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=30, help="每个码额度（分钟）")
    ap.add_argument("--count", type=int, default=1, help="生成几个码")
    ap.add_argument("--tag", default="", help="备注")
    args = ap.parse_args()

    print(f"生成 {args.count} 个授权码，每个 {args.minutes} 分钟：\n")
    for i in range(args.count):
        code = license.make_code(args.minutes * 60, args.tag)
        print(f"  {code}")


if __name__ == "__main__":
    main()
