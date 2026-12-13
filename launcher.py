import os

if __name__ == "__main__":
    # MuJoCo supplies the physics only. Three.js renders in the browser.
    os.environ["MUJOCO_GL"] = "disable"
    from alife.server import main

    main()
