try:
    from harness.runtime.product_server import main
except ImportError:
    from harness.builders.fallback_server import main

if __name__ == "__main__":
    main()
