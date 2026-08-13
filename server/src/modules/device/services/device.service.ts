import { Injectable } from '@nestjs/common';
import { PrismaService } from '@/common/prisma.service';
import { BaseService } from '@/common/crud';

/**
 * 设备管理服务
 *
 * 继承 BaseService 复用通用 CRUD（page/list/info/add/update/delete），
 * 本模块为标准 CRUD，无自定义业务方法。
 */
@Injectable()
export class DeviceService extends BaseService {
  constructor(protected prisma: PrismaService) {
    super(prisma, 'device');
  }
}
