import sys
from engine import KVEngine


def main():
    engine = KVEngine("data.db")
    for line in sys.stdin:
        output, should_exit = engine.execute_line(line)
        if output is not None:
            sys.stdout.write(output + "\n")
            sys.stdout.flush()
        if should_exit:
            break


if __name__ == "__main__":
    main()
