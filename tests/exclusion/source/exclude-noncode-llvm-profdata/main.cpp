int main(int argc, char *argv[]) {
    int n = 0;
    for (int i = 0; i < argc; i++) {
        if (i > 1) {
            n++;
        }
    }
    return n;
}
