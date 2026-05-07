import sys
from scripts.skill_core import LocalSkill


def main_cli():
    """终端 CLI 模式"""
    print("=" * 60)
    print("   作战任务拆分与六维能力需求评估 - 本地部署版 (CLI)")
    print("=" * 60)
    print("指令: clear(清空) / exit(退出)")
    print("-" * 60)

    try:
        skill = LocalSkill()
    except Exception as e:
        print(f"❌ 启动失败: {e}")
        input("按回车键退出...")
        return

    while True:
        try:
            user_input = input("\n👤 请输入: ").strip()

            if user_input.lower() == "exit":
                print("👋 再见")
                break
            if user_input.lower() == "clear":
                skill.clear()
                continue
            if not user_input:
                continue

            skill.run(user_input, stream=True)

        except KeyboardInterrupt:
            print("\n👋 程序中断")
            break
        except Exception as e:
            print(f"❌ 错误: {e}")


def main_gui():
    """PyQt5 GUI 模式"""
    from scripts.chat_gui import launch_gui
    launch_gui()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        main_cli()
    else:
        main_gui()
