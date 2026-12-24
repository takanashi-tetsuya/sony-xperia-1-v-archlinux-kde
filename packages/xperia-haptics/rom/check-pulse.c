// SPDX-License-Identifier: GPL-2.0-only
/* Private bench. One fixed effect on the verified device. */
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(void)
{
	struct ff_effect effect = {
		.type = FF_RUMBLE, .id = -1,
		.replay.length = 16,
		.u.rumble.strong_magnitude = 0xffff,
	};
	struct input_event play = { .type = EV_FF, .value = 1 };
	char name[64], path[64];
	int fd = -1, result;

	for (int i = 0; i < 128; ++i) {
		snprintf(path, sizeof(path), "/dev/input/event%d", i);
		fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
		if (fd < 0)
			continue;
		if (ioctl(fd, EVIOCGNAME(sizeof(name)), name) > 0 &&
		    !strcmp(name, "cs40l25-haptics"))
			break;
		close(fd);
		fd = -1;
	}
	if (fd < 0 || ioctl(fd, EVIOCSFF, &effect) || effect.id != 0)
		return 1;
	play.code = effect.id;
	result = write(fd, &play, sizeof(play)) == sizeof(play);
	usleep(450000);
	close(fd);
	return !result;
}
