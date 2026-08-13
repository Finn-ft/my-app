import { Module } from '@nestjs/common';
import { DeviceController } from './controllers/admin/device.controller';
import { DeviceService } from './services/device.service';

/**
 * 设备管理模块
 *
 * 聚合设备（Device）的控制器与服务，提供设备资产的标准 CRUD 能力。
 * 当前为独立功能模块，不依赖其他业务模块。
 */
@Module({
  controllers: [DeviceController],
  providers: [DeviceService],
  exports: [DeviceService],
})
export class DeviceModule {}
