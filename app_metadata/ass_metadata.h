#pragma once
/*
 * ASS (Advanced Streaming Software) - Application Metadata Definitions
 * This file is part of ASS.
 *
 * ASS is free software: you can redistribute it and/or modify it under the terms of the Affero GNU
 * General Public License as published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * ASS is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even
 * the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the Affero GNU
 * General Public License for more details.
 *
 * You should have received a copy of the Affero GNU General Public License along with ASS.
 * If not, see <https://www.gnu.org/licenses/>
 *
 * Copyright 2026 ludolpif <ludolpif@gmail.com>
 */

/*
 * Shared between SDL application initialization (SDL_SetAppMetadata)
 * and Windows executable resource compilation (.rc FileVersion/ProductVersion).
 *
 * All values here MUST remain simple string literals to remain strictly
 * compatible with the Windows Resource Compiler (rc.exe).
 */

#define ASS_APP_NAME            "ASS (Advanced Streaming Software)"
#define ASS_APP_TITLE           "ASS (Advanced Streaming Software)"
#define ASS_APP_SHORT_NAME      "ASS"
#define ASS_APP_IDENTIFIER      "org.ass-project.app"
#define ASS_APP_CREATOR         "ASS Project"
#define ASS_APP_COPYRIGHT       "Copyright (C) 2026 ASS Project"
#define ASS_APP_URL             "https://github.com/ass-project/ass"
#define ASS_APP_TYPE            "mediaplayer"
#define ASS_APP_DESCRIPTION     "Live Streaming & Compositing Software"
#define ASS_LICENSE_NAME_STR    "AGPL-3.0"
