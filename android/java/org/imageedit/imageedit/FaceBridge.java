package org.imageedit.imageedit;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.PointF;
import android.media.FaceDetector;

/**
 * Small JNI bridge around the platform face detector.
 *
 * pyjnius converts Java arrays to Python lists when they are returned, so the
 * Face[] that {@link FaceDetector#findFaces} fills in cannot be read back from
 * Python. This class keeps the array on the Java side and returns a flat
 * primitive array, which pyjnius converts to a normal Python list.
 */
public final class FaceBridge {

    private FaceBridge() {
    }

    /**
     * Detect faces in an encoded (PNG) image.
     *
     * @return a flat array of {@code [midX, midY, eyesDistance, confidence]}
     *         groups, in the decoded image's pixel coordinates
     */
    public static float[] detect(byte[] encoded, int maxFaces) {
        if (encoded == null || encoded.length == 0 || maxFaces < 1) {
            return new float[0];
        }
        Bitmap decoded = BitmapFactory.decodeByteArray(encoded, 0, encoded.length);
        if (decoded == null) {
            return new float[0];
        }
        Bitmap bitmap = decoded.getConfig() == Bitmap.Config.RGB_565
                ? decoded
                : decoded.copy(Bitmap.Config.RGB_565, false);
        if (bitmap == null) {
            return new float[0];
        }

        int width = bitmap.getWidth() & ~1;
        int height = bitmap.getHeight() & ~1;
        if (width < 24 || height < 24) {
            return new float[0];
        }
        if (width != bitmap.getWidth() || height != bitmap.getHeight()) {
            bitmap = Bitmap.createBitmap(bitmap, 0, 0, width, height);
        }

        FaceDetector detector = new FaceDetector(width, height, maxFaces);
        FaceDetector.Face[] faces = new FaceDetector.Face[maxFaces];
        int count = detector.findFaces(bitmap, faces);
        if (count <= 0) {
            return new float[0];
        }

        PointF midpoint = new PointF();
        float[] result = new float[count * 4];
        int written = 0;
        for (int i = 0; i < count; i++) {
            FaceDetector.Face face = faces[i];
            if (face == null) {
                continue;
            }
            face.getMidPoint(midpoint);
            result[written++] = midpoint.x;
            result[written++] = midpoint.y;
            result[written++] = face.eyesDistance();
            result[written++] = face.confidence();
        }
        if (written == result.length) {
            return result;
        }
        float[] trimmed = new float[written];
        System.arraycopy(result, 0, trimmed, 0, written);
        return trimmed;
    }
}
