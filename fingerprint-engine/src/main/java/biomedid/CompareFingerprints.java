package biomedid;

import com.machinezoo.sourceafis.FingerprintImage;
import com.machinezoo.sourceafis.FingerprintImageOptions;
import com.machinezoo.sourceafis.FingerprintMatcher;
import com.machinezoo.sourceafis.FingerprintTemplate;
import java.nio.file.Files;
import java.nio.file.Path;

public final class CompareFingerprints {
    private static FingerprintTemplate extract(String imageFile) throws Exception {
        byte[] imageBytes = Files.readAllBytes(Path.of(imageFile));
        FingerprintImage image = new FingerprintImage(
            imageBytes,
            new FingerprintImageOptions().dpi(500)
        );
        return new FingerprintTemplate(image);
    }

    public static void main(String[] args) {
        if (args.length != 3) {
            System.err.println("Usage: java -jar fingerprint-engine-0.1.0.jar <reference.tif> <same-finger.tif> <other-finger.tif>");
            System.exit(2);
        }
        try {
            FingerprintTemplate reference = extract(args[0]);
            FingerprintTemplate sameFinger = extract(args[1]);
            FingerprintTemplate otherFinger = extract(args[2]);
            FingerprintMatcher matcher = new FingerprintMatcher(reference);
            double sameScore = matcher.match(sameFinger);
            double otherScore = matcher.match(otherFinger);
            System.out.printf(java.util.Locale.ROOT, "MEME_DOIGT=%.6f%n", sameScore);
            System.out.printf(java.util.Locale.ROOT, "AUTRE_DOIGT=%.6f%n", otherScore);
            System.out.println("MEME_SUPERIEUR=" + (sameScore > otherScore));
            System.out.println("NOTE: scores bruts SourceAFIS, aucun seuil calibre pour BioMed-ID.");
        } catch (Exception error) {
            System.err.println("ERROR=" + error.getClass().getSimpleName());
            System.exit(1);
        }
    }
}
