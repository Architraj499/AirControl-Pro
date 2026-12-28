
import cv2
import mediapipe as mp
import numpy as np
import pyvirtualcam

from pathlib import Path


# ==========================================
# CONFIGURATION
# ==========================================

MODEL_PATH = Path("models/selfie_multiclass_256x256.tflite")

WIDTH = 640
HEIGHT = 480
FPS = 20

CONFIDENCE_THRESHOLD = 0.18


# ==========================================
# MAIN APPLICATION
# ==========================================

def main():

    if not MODEL_PATH.exists():
        print("Segmentation model not found!")
        return

    BaseOptions = mp.tasks.BaseOptions
    Vision = mp.tasks.vision

    # Create segmentation model
    options = Vision.ImageSegmenterOptions(
        base_options=BaseOptions(
            model_asset_path=str(MODEL_PATH)
        ),
        output_confidence_masks=True,
        output_category_mask=False
    )

    segmenter = Vision.ImageSegmenter.create_from_options(options)

    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

    if not camera.isOpened():
        print("Could not open webcam.")
        segmenter.close()
        return

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
    camera.set(cv2.CAP_PROP_FPS, FPS)

    background = None
    invisible = False

    print("\n================================")
    print("AIRCONTROL INVISIBILITY 2.0")
    print("================================")
    print("B = Capture empty-room background")
    print("I = Toggle invisibility")
    print("R = Recapture background")
    print("Q = Quit")
    print("================================")
    print("Move completely out of frame before pressing B.")

    try:

        with pyvirtualcam.Camera(
            width=WIDTH,
            height=HEIGHT,
            fps=FPS,
            fmt=pyvirtualcam.PixelFormat.BGR
        ) as virtual_camera:

            print("\nVirtual camera connected:", virtual_camera.device)

            while True:

                success, frame = camera.read()

                if not success:
                    print("Camera frame unavailable.")
                    break

                frame = cv2.resize(
                    frame,
                    (WIDTH, HEIGHT)
                )

                # Clean output frame
                output_frame = frame.copy()

                # ==================================
                # INVISIBILITY PROCESSING
                # ==================================

                if invisible and background is not None:

                    rgb = cv2.cvtColor(
                        frame,
                        cv2.COLOR_BGR2RGB
                    )

                    mp_image = mp.Image(
                        image_format=mp.ImageFormat.SRGB,
                        data=rgb
                    )

                    result = segmenter.segment(mp_image)

                    # Get confidence masks
                    masks = [
                        mask.numpy_view()
                        for mask in result.confidence_masks
                    ]

                    if len(masks) < 2:
                        print("Invalid segmentation masks.")
                        break

                    # Combine person classes, excluding background
                    foreground = np.sum(
                        masks[1:],
                        axis=0
                    )

                    foreground = np.clip(
                        foreground,
                        0.0,
                        1.0
                    )

                    # Resize mask
                    foreground = cv2.resize(
                        foreground,
                        (WIDTH, HEIGHT),
                        interpolation=cv2.INTER_LINEAR
                    )

                    # Create binary foreground mask
                    binary_mask = (
                        foreground > CONFIDENCE_THRESHOLD
                    ).astype(np.uint8)

                    # Fill small gaps inside silhouette
                    close_kernel = np.ones(
                        (7, 7),
                        np.uint8
                    )

                    binary_mask = cv2.morphologyEx(
                        binary_mask,
                        cv2.MORPH_CLOSE,
                        close_kernel
                    )

                    # Expand silhouette slightly
                    dilate_kernel = np.ones(
                        (7, 7),
                        np.uint8
                    )

                    binary_mask = cv2.dilate(
                        binary_mask,
                        dilate_kernel,
                        iterations=2
                    )

                    # Smooth mask boundaries
                    alpha = cv2.GaussianBlur(
                        binary_mask.astype(np.float32),
                        (5, 5),
                        0
                    )

                    alpha = np.clip(
                        alpha,
                        0.0,
                        1.0
                    )

                    alpha = alpha[:, :, np.newaxis]

                    # Replace foreground with clean background
                    output_frame = (
                        frame.astype(np.float32) * (1 - alpha)
                        + background.astype(np.float32) * alpha
                    ).astype(np.uint8)

                # ==================================
                # PREVIEW WINDOW
                # ==================================

                display = output_frame.copy()

                if background is None:
                    status = "CAPTURE BACKGROUND (B)"

                elif invisible:
                    status = "INVISIBILITY: ON"

                else:
                    status = "INVISIBILITY: OFF"

                cv2.putText(
                    display,
                    status,
                    (15, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2
                )

                cv2.imshow(
                    "AirControl - Invisibility 2.0",
                    display
                )

                # ==================================
                # OBS VIRTUAL CAMERA OUTPUT
                # ==================================

                # Send clean BGR frame without preview text
                virtual_camera.send(output_frame)

                virtual_camera.sleep_until_next_frame()

                # ==================================
                # KEYBOARD CONTROLS
                # ==================================

                key = cv2.waitKey(1) & 0xFF

                # Capture background
                if key == ord("b") or key == ord("r"):

                    if invisible:
                        print("Turn invisibility OFF before capturing.")

                    else:
                        background = frame.copy()
                        print("Background captured successfully!")

                # Toggle invisibility
                elif key == ord("i"):

                    if background is None:
                        print("Capture background first using B.")

                    else:
                        invisible = not invisible

                        print(
                            "Invisibility:",
                            "ON" if invisible else "OFF"
                        )

                # Exit
                elif key == ord("q"):
                    break

    except Exception as error:
        print("\nApplication error:", error)

    finally:

        camera.release()
        segmenter.close()
        cv2.destroyAllWindows()

        print("\nInvisibility test stopped.")


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":
    main()
