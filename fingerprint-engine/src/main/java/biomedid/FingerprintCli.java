package biomedid;

import com.machinezoo.sourceafis.FingerprintImage;
import com.machinezoo.sourceafis.FingerprintImageOptions;
import com.machinezoo.sourceafis.FingerprintMatcher;
import com.machinezoo.sourceafis.FingerprintTemplate;

import java.io.DataInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/**
 * SourceAFIS command line bridge.
 *
 * The file-based commands are limited to local research evaluation. The
 * match-templates-stdin command is the application path. It accepts one
 * bounded binary request and never creates a plaintext gallery or writes a
 * biometric template to disk.
 */
public final class FingerprintCli {
    private static final Pattern IDENTIFIER = Pattern.compile("[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}");
    private static final Pattern NUMERIC_IDENTIFIER = Pattern.compile("[0-9]+");
    private static final String TEMPLATE_EXTENSION = ".cbor";
    private static final byte[] MATCH_MAGIC = "BMEDFP1".getBytes(StandardCharsets.US_ASCII);
    private static final int MAX_IMAGE_BYTES = 10 * 1024 * 1024;
    private static final int MAX_TEMPLATE_BYTES = 1024 * 1024;
    private static final int MAX_REFERENCES = 500;
    private static final int MAX_PROTOCOL_BYTES = 64 * 1024 * 1024;

    private record RankedCandidate(String identifier, double score) { }

    private record InMemoryReference(String identifier, byte[] templateBytes) { }

    private static FingerprintTemplate extractBytes(byte[] imageBytes) {
        FingerprintImage image = new FingerprintImage(
            imageBytes,
            new FingerprintImageOptions().dpi(500)
        );
        return new FingerprintTemplate(image);
    }

    private static FingerprintTemplate extract(Path imagePath) throws Exception {
        return extractBytes(Files.readAllBytes(imagePath));
    }

    private static FingerprintTemplate extractStdin() throws IOException {
        byte[] imageBytes = System.in.readNBytes(MAX_IMAGE_BYTES + 1);
        if (imageBytes.length == 0 || imageBytes.length > MAX_IMAGE_BYTES) {
            throw new IllegalArgumentException("INVALID_IMAGE_SIZE");
        }
        return extractBytes(imageBytes);
    }

    private static List<Path> subdirectories(Path datasetRoot) throws Exception {
        try (Stream<Path> entries = Files.list(datasetRoot)) {
            return entries.filter(Files::isDirectory)
                .filter(item -> NUMERIC_IDENTIFIER.matcher(item.getFileName().toString()).matches())
                .sorted(Comparator.comparing(item -> item.getFileName().toString()))
                .toList();
        }
    }

    private static List<Path> templateFiles(Path galleryRoot) throws Exception {
        try (Stream<Path> entries = Files.list(galleryRoot)) {
            return entries.filter(Files::isRegularFile)
                .filter(item -> item.getFileName().toString().matches("[0-9]+\\.cbor"))
                .sorted(Comparator.comparing(item -> item.getFileName().toString()))
                .toList();
        }
    }

    private static void enroll(Path datasetRoot, Path galleryRoot) throws Exception {
        if (!Files.isDirectory(datasetRoot)) {
            throw new IllegalArgumentException("Dataset introuvable");
        }
        if (Files.exists(galleryRoot)) {
            throw new IllegalArgumentException("Galerie deja existante");
        }
        List<Path> identities = subdirectories(datasetRoot);
        if (identities.isEmpty()) {
            throw new IllegalArgumentException("Aucun sous-dossier numerique trouve");
        }
        for (Path identityDir : identities) {
            String identifier = identityDir.getFileName().toString();
            Path referenceImage = identityDir.resolve(identifier + "_1.tif");
            if (!Files.isRegularFile(referenceImage)) {
                throw new IllegalArgumentException("Reference manquante");
            }
        }
        Files.createDirectories(galleryRoot);
        int enrolledCount = 0;
        for (Path identityDir : identities) {
            String identifier = identityDir.getFileName().toString();
            Path referenceImage = identityDir.resolve(identifier + "_1.tif");
            FingerprintTemplate template = extract(referenceImage);
            Files.write(galleryRoot.resolve(identifier + TEMPLATE_EXTENSION), template.toByteArray());
            enrolledCount++;
            System.out.println("ENROLLED=" + identifier);
        }
        System.out.println("GALLERY_SIZE=" + enrolledCount);
        System.out.println("WARNING=UNENCRYPTED_TEMPLATES_FOR_LOCAL_TEST_ONLY");
    }

    private static void search(Path galleryRoot, Path queryImage) throws Exception {
        if (!Files.isRegularFile(queryImage)) {
            throw new IllegalArgumentException("Image requete introuvable");
        }
        searchTemplate(galleryRoot, extract(queryImage), queryImage.getFileName().toString(), null);
    }

    private static void extractStdinTemplate() throws Exception {
        byte[] serializedTemplate = extractStdin().toByteArray();
        System.out.write(serializedTemplate);
        System.out.flush();
    }

    private static Set<String> parseAllowedIds(String csv) {
        if (csv == null || csv.isBlank() || csv.length() > 8192) {
            throw new IllegalArgumentException("INVALID_ACTIVE_REFERENCE_SET");
        }
        Set<String> allowed = new HashSet<>();
        for (String identifier : csv.split(",", -1)) {
            if (!NUMERIC_IDENTIFIER.matcher(identifier).matches() || !allowed.add(identifier)) {
                throw new IllegalArgumentException("INVALID_ACTIVE_REFERENCE_SET");
            }
        }
        return allowed;
    }

    private static void searchActiveStdin(Path galleryRoot, String allowedCsv) throws Exception {
        searchTemplate(galleryRoot, extractStdin(), "STDIN", parseAllowedIds(allowedCsv));
    }

    private static void searchStdin(Path galleryRoot) throws Exception {
        searchTemplate(galleryRoot, extractStdin(), "STDIN", null);
    }

    private static void searchTemplate(
        Path galleryRoot,
        FingerprintTemplate query,
        String queryLabel,
        Set<String> allowedIds
    ) throws Exception {
        if (!Files.isDirectory(galleryRoot)) {
            throw new IllegalArgumentException("Galerie introuvable");
        }
        List<Path> references = templateFiles(galleryRoot);
        if (allowedIds != null) {
            Set<String> foundIds = new HashSet<>();
            List<Path> filtered = new ArrayList<>();
            for (Path referencePath : references) {
                String filename = referencePath.getFileName().toString();
                String identifier = filename.substring(0, filename.length() - TEMPLATE_EXTENSION.length());
                if (allowedIds.contains(identifier)) {
                    filtered.add(referencePath);
                    foundIds.add(identifier);
                }
            }
            if (!foundIds.equals(allowedIds)) {
                throw new IllegalArgumentException("ACTIVE_REFERENCE_MISSING");
            }
            references = filtered;
        }
        if (references.isEmpty()) {
            throw new IllegalArgumentException("Galerie vide");
        }
        FingerprintMatcher matcher = new FingerprintMatcher(query);
        List<RankedCandidate> ranking = new ArrayList<>();
        for (Path referencePath : references) {
            String filename = referencePath.getFileName().toString();
            String identifier = filename.substring(0, filename.length() - TEMPLATE_EXTENSION.length());
            FingerprintTemplate reference = new FingerprintTemplate(Files.readAllBytes(referencePath));
            double score = matcher.match(reference);
            if (!Double.isFinite(score)) {
                throw new IllegalStateException("Score non fini");
            }
            ranking.add(new RankedCandidate(identifier, score));
        }
        printRanking(queryLabel, ranking);
    }

    private static void matchTemplatesStdin() throws Exception {
        MatchRequest request = readMatchRequest();
        FingerprintTemplate query = new FingerprintTemplate(request.queryTemplate());
        FingerprintMatcher matcher = new FingerprintMatcher(query);
        List<RankedCandidate> ranking = new ArrayList<>();
        for (InMemoryReference reference : request.references()) {
            FingerprintTemplate template = new FingerprintTemplate(reference.templateBytes());
            double score = matcher.match(template);
            if (!Double.isFinite(score)) {
                throw new IllegalStateException("Score non fini");
            }
            ranking.add(new RankedCandidate(reference.identifier(), score));
        }
        printRanking("STDIN", ranking);
    }

    private static void printRanking(String queryLabel, List<RankedCandidate> ranking) {
        ranking.sort(Comparator.comparingDouble(RankedCandidate::score).reversed()
            .thenComparing(RankedCandidate::identifier));
        System.out.println("QUERY=" + queryLabel);
        System.out.println("GALLERY_SIZE=" + ranking.size());
        for (int index = 0; index < ranking.size(); index++) {
            RankedCandidate result = ranking.get(index);
            System.out.printf(Locale.ROOT, "RANK_%d=%s;SCORE=%.6f%n",
                index + 1, result.identifier(), result.score());
        }
        System.out.println("BEST_CANDIDATE=" + ranking.get(0).identifier());
        System.out.println("DECISION=NOT_CALIBRATED");
        System.out.println("WARNING=BEST_CANDIDATE_IS_NOT_CONFIRMED_IDENTITY");
    }

    private record MatchRequest(byte[] queryTemplate, List<InMemoryReference> references) { }

    private static final class LimitedInputStream extends FilterInputStream {
        private final long maxBytes;
        private long bytesRead;

        private LimitedInputStream(InputStream input, long maxBytes) {
            super(input);
            this.maxBytes = maxBytes;
        }

        @Override
        public int read() throws IOException {
            int value = super.read();
            if (value >= 0) {
                account(1);
            }
            return value;
        }

        @Override
        public int read(byte[] buffer, int offset, int length) throws IOException {
            int read = super.read(buffer, offset, length);
            if (read > 0) {
                account(read);
            }
            return read;
        }

        private void account(long count) throws IOException {
            bytesRead += count;
            if (bytesRead > maxBytes) {
                throw new IOException("INPUT_TOO_LARGE");
            }
        }
    }

    private static MatchRequest readMatchRequest() throws IOException {
        LimitedInputStream limited = new LimitedInputStream(System.in, MAX_PROTOCOL_BYTES);
        DataInputStream input = new DataInputStream(limited);
        byte[] magic = readBytes(input, MATCH_MAGIC.length);
        if (!Arrays.equals(magic, MATCH_MAGIC)) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        int count = input.readInt();
        if (count <= 0 || count > MAX_REFERENCES) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        byte[] query = readBlob(input, MAX_TEMPLATE_BYTES);
        List<InMemoryReference> references = new ArrayList<>(count);
        Set<String> identifiers = new HashSet<>();
        for (int index = 0; index < count; index++) {
            String identifier = readIdentifier(input);
            if (!identifiers.add(identifier)) {
                throw new IOException("INVALID_MATCH_REQUEST");
            }
            references.add(new InMemoryReference(identifier, readBlob(input, MAX_TEMPLATE_BYTES)));
        }
        if (input.read() != -1) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        return new MatchRequest(query, references);
    }

    private static byte[] readBytes(DataInputStream input, int length) throws IOException {
        byte[] value = new byte[length];
        input.readFully(value);
        return value;
    }

    private static byte[] readBlob(DataInputStream input, int maximum) throws IOException {
        int length = input.readInt();
        if (length <= 0 || length > maximum) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        return readBytes(input, length);
    }

    private static String readIdentifier(DataInputStream input) throws IOException {
        int length = input.readInt();
        if (length <= 0 || length > 128) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        String identifier = new String(readBytes(input, length), StandardCharsets.UTF_8);
        if (!IDENTIFIER.matcher(identifier).matches()) {
            throw new IOException("INVALID_MATCH_REQUEST");
        }
        return identifier;
    }

    private static void usage() {
        System.err.println("Usage:");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar enroll <dataset/fingerprint> <new-gallery-dir>");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar search <gallery-dir> <query.tif>");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar search-stdin <gallery-dir> < query.tif");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar extract-stdin < query.tif");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar search-active-stdin <gallery-dir> <active-ids> < query.tif");
        System.err.println("  java -jar fingerprint-engine-0.1.0.jar match-templates-stdin < request.bin");
    }

    public static void main(String[] args) {
        boolean inMemoryCommand = args.length == 1 && "match-templates-stdin".equals(args[0]);
        if (!(
            (args.length == 3 && ("enroll".equals(args[0]) || "search".equals(args[0])))
                || (args.length == 2 && "search-stdin".equals(args[0]))
                || (args.length == 3 && "search-active-stdin".equals(args[0]))
                || (args.length == 1 && ("extract-stdin".equals(args[0]) || inMemoryCommand))
        )) {
            usage();
            System.exit(2);
        }
        try {
            if ("enroll".equals(args[0])) {
                enroll(Path.of(args[1]), Path.of(args[2]));
            } else if ("search".equals(args[0])) {
                search(Path.of(args[1]), Path.of(args[2]));
            } else if ("search-stdin".equals(args[0])) {
                searchStdin(Path.of(args[1]));
            } else if ("search-active-stdin".equals(args[0])) {
                searchActiveStdin(Path.of(args[1]), args[2]);
            } else if ("extract-stdin".equals(args[0])) {
                extractStdinTemplate();
            } else {
                matchTemplatesStdin();
            }
        } catch (Exception error) {
            if (inMemoryCommand) {
                System.err.println("ERROR=INVALID_MATCH_REQUEST");
            } else {
                System.err.println("ERROR=" + error.getClass().getSimpleName());
            }
            System.exit(1);
        }
    }
}
