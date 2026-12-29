// Private callback between the build copy of UnRAR and Heme.
#define FG_STORED 0x46475354
struct FGStored {
    int input;
    int64_t offset, length;
    uint32_t crc;
};
