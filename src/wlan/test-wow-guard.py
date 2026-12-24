"""Exercise the shipped early-return hunk without inducing a radio crash."""
from pathlib import Path
import subprocess
import tempfile

patch = Path(__file__).with_name('wow-guard.patch').read_text()
body = '\n'.join(row[1:] for row in patch.splitlines()
                 if row.startswith('+') and not row.startswith('+++'))
assert 'test_bit(' in body and 'return ret;' in body
unit = r"""
#include <assert.h>
#include <errno.h>
#define ATH12K_FLAG_CRASH_FLUSH 3
#define test_bit(n, p) (*(p) & (1UL << (n)))
struct base { unsigned long dev_flags; };
struct radio { struct base *ab; };
static int resume(struct radio *ar, int ret, int *fallback)
{
@GUARD@
    *fallback = 1;
    return ret ? 1 : 0;
}
int main(void)
{
    int errors[] = {0, -ESHUTDOWN, -EAGAIN, -ETIMEDOUT, -ENOBUFS, -EIO};
    for (unsigned long flags = 0; flags < 32; ++flags) {
        struct base ab = {flags};
        struct radio ar = {&ab};
        for (unsigned i = 0; i < sizeof errors / sizeof *errors; ++i) {
            int err = errors[i], fallback = 0;
            int result = resume(&ar, err, &fallback);
            int stop = err == -ESHUTDOWN && (flags & (1UL << ATH12K_FLAG_CRASH_FLUSH));
            assert(fallback == !stop);
            assert(result == (stop ? err : !!err));
            assert(ab.dev_flags == flags);
        }
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / 'wow-check'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-x', 'c',
                    '-', '-o', exe], input=unit.replace('@GUARD@', body), text=True, check=True)
    subprocess.run([exe], check=True)
print('WoWLAN crash-flush early return and fallback selection OK')
